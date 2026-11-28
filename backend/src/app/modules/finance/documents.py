"""Documentos de cobros en PDF, con la plantilla de la productora: la constancia de un cobro y
el resumen de cuenta del cliente para un evento. Llevan venta: solo quien ve márgenes."""

from pathlib import Path
from uuid import UUID

from sqlalchemy import select

from app.core.db import AppSession
from app.core.errors import AppError, not_found
from app.core.permissions import Permission
from app.modules.auth import TenantContext
from app.modules.catalog import today_ar
from app.modules.clients import Client
from app.modules.events import get_event
from app.modules.finance import payments
from app.modules.finance.models import Payment, PaymentDirection, PaymentKind, PaymentMethod
from app.modules.printing import (
    branding_for,
    document,
    format_day,
    format_money,
    organization_header,
)

TEMPLATES = Path(__file__).parent / "templates"
KIND = {PaymentKind.DEPOSIT: "Anticipo", PaymentKind.BALANCE: "Saldo", PaymentKind.OTHER: "Pago"}
METHOD = {
    PaymentMethod.TRANSFER: "Transferencia",
    PaymentMethod.CASH: "Efectivo",
    PaymentMethod.CHECK: "Cheque",
    PaymentMethod.CARD: "Tarjeta",
    PaymentMethod.OTHER: "Otro",
}


def _margins(ctx: TenantContext) -> None:
    if not ctx.can(Permission.MARGIN_VIEW):
        raise AppError(403, "permission_denied", "No tenés permiso para esta acción")


def _client_name(db: AppSession, client_id: UUID) -> str:
    row = db.execute(select(Client.legal_name, Client.name).where(Client.id == client_id)).first()
    return (row[0] or row[1]) if row else ""


def receipt_pdf(db: AppSession, ctx: TenantContext, payment_id: UUID) -> tuple[bytes, str]:
    _margins(ctx)
    payment = db.execute(
        select(Payment).where(
            Payment.id == payment_id, Payment.organization_id == ctx.organization_id
        )
    ).scalar_one_or_none()
    if payment is None or payment.direction != PaymentDirection.IN.value:
        raise not_found()
    if payment.paid_on is None or payment.voided_at is not None:
        raise AppError(409, "not_collected", "La constancia sale de un cobro ya hecho")
    event = get_event(db, ctx, payment.event_id)
    account = payments.event_payments(db, ctx, event.id).client
    client = _client_name(db, event.client_id)
    ref = payment.id.hex[-8:].upper()
    pdf = document(
        "receipt.html",
        branding=branding_for(db, ctx.organization_id),
        organization=organization_header(db, ctx.organization_id),
        folder=TEMPLATES,
        p={
            "amount": str(payment.amount),
            "currency": payment.currency,
            "amount_base": str(payment.amount_base),
            "fx_rate": str(payment.fx_rate.normalize()),
            "paid_on": payment.paid_on.isoformat(),
            "description": payment.description,
        },
        ref=ref,
        client=client,
        kind=KIND[PaymentKind(payment.kind)],
        method=METHOD[PaymentMethod(payment.method)] if payment.method else None,
        event={"number": event.number, "name": event.name},
        collected=str(account.collected) if account else "0.00",
        pending=str(account.pending) if account else "0.00",
        money=format_money,
    )
    return pdf, f"Constancia de cobro {ref} - {client}.pdf"


def statement_pdf(db: AppSession, ctx: TenantContext, event_id: UUID) -> tuple[bytes, str]:
    _margins(ctx)
    event = get_event(db, ctx, event_id)
    account = payments.event_payments(db, ctx, event.id).client
    if account is None:  # pragma: no cover - con margin.view siempre viene
        raise not_found()
    rows = []
    for p in account.payments:
        if p.voided_at:
            continue
        state = (
            f"Cobrado el {format_day(p.paid_on)}"
            if p.paid_on
            else (f"Vence el {format_day(p.due_date)}" + (" (vencido)" if p.overdue else ""))
        )
        rows.append(
            {
                "kind": KIND[p.kind],
                "description": p.description,
                "state": state,
                "amount": str(p.amount),
                "currency": p.currency.value,
            }
        )
    client = _client_name(db, event.client_id)
    pdf = document(
        "statement.html",
        branding=branding_for(db, ctx.organization_id),
        organization=organization_header(db, ctx.organization_id),
        folder=TEMPLATES,
        client=client,
        event={"number": event.number, "name": event.name},
        today=today_ar().isoformat(),
        sale_net=str(account.sale_net) if account.sale_net is not None else None,
        collected=str(account.collected),
        pending=str(account.pending),
        rows=rows,
        money=format_money,
    )
    return pdf, f"Resumen de cuenta - Evento {event.number} - {client}.pdf"
