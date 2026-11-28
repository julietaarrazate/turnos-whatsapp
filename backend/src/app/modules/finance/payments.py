"""Pagos a proveedores y cobros al cliente de cada evento (señas, saldos y vencimientos).

- Los pagos (OUT) los ve quien ve costos; los cobros (IN) y la caja, quien ve márgenes (la venta
  y el costo juntos son el margen).
- Los pagos los carga quien carga gastos; los cobros, quien decide propuestas.
- Uno programado se edita o se borra; uno ya hecho no: se anula con motivo y queda registrado.
"""

from collections import OrderedDict
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select

from app.core.db import AppSession
from app.core.errors import AppError, not_found
from app.core.permissions import Permission
from app.core.security import utcnow
from app.modules.audit import record
from app.modules.auth import TenantContext
from app.modules.budgets import baseline_lines, version_totals
from app.modules.catalog import supplier_name, today_ar
from app.modules.clients import Client
from app.modules.events import Event, EventStatus, get_event
from app.modules.finance.models import (
    ExpenseCurrency,
    Payment,
    PaymentDirection,
    PaymentKind,
    PaymentMethod,
)
from app.modules.finance.schemas import (
    ClientAccount,
    DuePayment,
    DuePaymentsOut,
    EventPaymentsOut,
    PaymentIn,
    PaymentOut,
    PaymentUpdate,
    PaymentVoid,
    SupplierAccount,
)
from app.modules.pricing import latest_fx_rate

CENT = Decimal("0.01")
RATE = Decimal("0.000001")
ZERO = Decimal("0.00")
# Plata del evento: desde que se aprobó (seña del cliente, señas a proveedores) hasta siempre
# (un saldo puede cobrarse después del cierre). Un evento perdido nunca tuvo plata.
_ALLOWED = {
    EventStatus.APPROVED,
    EventStatus.IN_PRODUCTION,
    EventStatus.COMPLETED,
    EventStatus.CLOSED,
    EventStatus.CANCELLED,
}
NO_SUPPLIER = "Otros pagos"


def _can_see(ctx: TenantContext, direction: PaymentDirection) -> bool:
    return ctx.can(
        Permission.COST_VIEW if direction is PaymentDirection.OUT else Permission.MARGIN_VIEW
    )


def _can_write(ctx: TenantContext, direction: PaymentDirection) -> bool:
    if direction is PaymentDirection.OUT:
        return ctx.can(Permission.EXPENSES_EDIT)
    return ctx.can(Permission.PROPOSAL_DECIDE) and ctx.can(Permission.MARGIN_VIEW)


def _require_write(ctx: TenantContext, direction: PaymentDirection) -> None:
    if not _can_write(ctx, direction):
        raise AppError(403, "permission_denied", "No tenés permiso para esta acción")


def _event(db: AppSession, ctx: TenantContext, event_id: UUID) -> Event:
    event = get_event(db, ctx, event_id)
    if EventStatus(event.status) not in _ALLOWED:
        raise AppError(
            409, "event_not_approved", "Los pagos y cobros se cargan desde que el evento se aprueba"
        )
    return event


def _payment(db: AppSession, ctx: TenantContext, payment_id: UUID) -> Payment:
    payment = db.execute(
        select(Payment)
        .where(Payment.id == payment_id, Payment.organization_id == ctx.organization_id)
        .with_for_update()
    ).scalar_one_or_none()
    # Un cobro para quien no ve márgenes "no existe" (igual que algo de otra organización).
    if payment is None or not _can_see(ctx, PaymentDirection(payment.direction)):
        raise not_found()
    return payment


def _apply_amount(db: AppSession, ctx: TenantContext, payment: Payment, explicit: set[str]) -> None:
    if payment.currency == ExpenseCurrency.ARS.value:
        payment.fx_rate = Decimal(1)
    elif "fx_rate" not in explicit:
        fx = latest_fx_rate(db, ctx, payment.currency)
        if fx is None:
            raise AppError(
                422, "fx_rate_required", "Cargá el tipo de cambio del dólar o indicalo en el pago"
            )
        payment.fx_rate = fx.rate
    payment.fx_rate = payment.fx_rate.quantize(RATE)
    payment.amount_base = (payment.amount * payment.fx_rate).quantize(CENT)


def _snapshot(payment: Payment) -> dict[str, Any]:
    return {
        "direction": payment.direction,
        "kind": payment.kind,
        "amount": str(payment.amount),
        "currency": payment.currency,
        "due_date": payment.due_date.isoformat() if payment.due_date else None,
        "paid_on": payment.paid_on.isoformat() if payment.paid_on else None,
    }


def _audit(db: AppSession, ctx: TenantContext, action: str, payment: Payment) -> None:
    record(
        db,
        organization_id=ctx.organization_id,
        action=action,
        entity_type="payment",
        entity_id=payment.id,
        actor_user_id=ctx.user_id,
        after=_snapshot(payment),
        ip=ctx.client.ip,
        user_agent=ctx.client.user_agent,
    )


def _out(payment: Payment, names: dict[UUID, str], today: date) -> PaymentOut:
    return PaymentOut(
        id=payment.id,
        event_id=payment.event_id,
        direction=PaymentDirection(payment.direction),
        supplier_id=payment.supplier_id,
        supplier_name=names.get(payment.supplier_id) if payment.supplier_id else None,
        kind=PaymentKind(payment.kind),
        description=payment.description,
        amount=payment.amount,
        currency=ExpenseCurrency(payment.currency),
        fx_rate=payment.fx_rate,
        amount_base=payment.amount_base,
        due_date=payment.due_date,
        paid_on=payment.paid_on,
        method=PaymentMethod(payment.method) if payment.method else None,
        overdue=_overdue(payment, today),
        voided_at=payment.voided_at,
        void_reason=payment.void_reason,
    )


def _overdue(payment: Payment, today: date) -> bool:
    return (
        payment.voided_at is None
        and payment.paid_on is None
        and payment.due_date is not None
        and payment.due_date < today
    )


def _sum(payments: list[Payment], *, paid: bool) -> Decimal:
    return sum(
        (
            p.amount_base
            for p in payments
            if p.voided_at is None and (p.paid_on is not None) is paid
        ),
        ZERO,
    )


def _supplier_names(db: AppSession, ctx: TenantContext, ids: set[UUID]) -> dict[UUID, str]:
    return {sid: supplier_name(db, ctx, sid) for sid in ids}


def event_payments(db: AppSession, ctx: TenantContext, event_id: UUID) -> EventPaymentsOut:
    event = get_event(db, ctx, event_id)
    rows = list(
        db.scalars(
            select(Payment)
            .where(Payment.organization_id == ctx.organization_id, Payment.event_id == event.id)
            .order_by(Payment.due_date.nulls_last(), Payment.paid_on, Payment.created_at)
        )
    )
    today = today_ar()
    out_rows = [p for p in rows if p.direction == PaymentDirection.OUT.value]
    in_rows = [p for p in rows if p.direction == PaymentDirection.IN.value]

    # Proveedores: los de la versión aceptada (con lo presupuestado) y los que tengan pagos.
    budgeted: OrderedDict[UUID | None, Decimal] = OrderedDict()
    names: dict[UUID, str] = {}
    if event.accepted_budget_version_id:
        for line in baseline_lines(db, ctx.organization_id, event.accepted_budget_version_id):
            if line.supplier_id is None:
                continue
            budgeted[line.supplier_id] = budgeted.get(line.supplier_id, ZERO) + line.cost_total
            names[line.supplier_id] = line.supplier_name or ""
    missing = {p.supplier_id for p in out_rows if p.supplier_id and p.supplier_id not in names}
    names.update(_supplier_names(db, ctx, missing))
    keys: list[UUID | None] = list(budgeted)
    keys += [sid for sid in dict.fromkeys(p.supplier_id for p in out_rows) if sid not in keys]

    suppliers = []
    for sid in keys:
        mine = [p for p in out_rows if p.supplier_id == sid]
        suppliers.append(
            SupplierAccount(
                supplier_id=sid,
                supplier_name=names.get(sid, "") if sid else NO_SUPPLIER,
                budgeted_cost=budgeted.get(sid),
                paid=_sum(mine, paid=True),
                pending=_sum(mine, paid=False),
                payments=[_out(p, names, today) for p in mine],
            )
        )

    margins = ctx.can(Permission.MARGIN_VIEW)
    client = None
    cash = None
    if margins:
        client_name = db.scalar(select(Client.name).where(Client.id == event.client_id)) or ""
        totals = (
            version_totals(db, ctx.organization_id, event.accepted_budget_version_id)
            if event.accepted_budget_version_id
            else None
        )
        collected = _sum(in_rows, paid=True)
        client = ClientAccount(
            client_name=client_name,
            sale_net=totals.sale_net if totals else None,
            collected=collected,
            pending=_sum(in_rows, paid=False),
            payments=[_out(p, names, today) for p in in_rows],
        )
        cash = collected - _sum(out_rows, paid=True)

    allowed = EventStatus(event.status) in _ALLOWED
    return EventPaymentsOut(
        suppliers=suppliers,
        paid_out=_sum(out_rows, paid=True),
        pending_out=_sum(out_rows, paid=False),
        client=client,
        cash=cash,
        can_pay=allowed and _can_write(ctx, PaymentDirection.OUT),
        can_collect=allowed and _can_write(ctx, PaymentDirection.IN),
    )


def create(db: AppSession, ctx: TenantContext, event_id: UUID, body: PaymentIn) -> EventPaymentsOut:
    _require_write(ctx, body.direction)
    event = _event(db, ctx, event_id)
    if body.direction is PaymentDirection.IN and body.supplier_id is not None:
        raise AppError(422, "supplier_only_out", "Un cobro al cliente no lleva proveedor")
    if body.due_date is None and body.paid_on is None:
        raise AppError(422, "due_or_paid", "Indicá el vencimiento o la fecha en que se pagó")
    if body.supplier_id is not None:
        supplier_name(db, ctx, body.supplier_id)  # 404 si no es de esta organización
    payment = Payment(
        organization_id=ctx.organization_id,
        event_id=event.id,
        direction=body.direction.value,
        supplier_id=body.supplier_id,
        kind=body.kind.value,
        description=(body.description or "").strip() or None,
        amount=body.amount,
        currency=body.currency.value,
        fx_rate=body.fx_rate or Decimal(1),
        due_date=body.due_date,
        paid_on=body.paid_on,
        method=body.method.value if body.method else None,
        created_by=ctx.user_id,
    )
    _apply_amount(db, ctx, payment, body.model_fields_set)
    db.add(payment)
    db.flush()
    _audit(db, ctx, "payment.created", payment)
    return event_payments(db, ctx, event.id)


def update(
    db: AppSession, ctx: TenantContext, payment_id: UUID, body: PaymentUpdate
) -> EventPaymentsOut:
    payment = _payment(db, ctx, payment_id)
    _require_write(ctx, PaymentDirection(payment.direction))
    _event(db, ctx, payment.event_id)
    if payment.voided_at is not None or payment.paid_on is not None:
        raise AppError(
            409, "payment_done", "Un pago ya hecho no se cambia: anulalo y cargalo de nuevo"
        )
    fields = body.model_fields_set
    for name in ("kind", "method", "currency"):
        if name in fields:
            value = getattr(body, name)
            setattr(payment, name, value.value if value is not None else None)
    for name in ("description", "due_date", "paid_on"):
        if name in fields:
            setattr(payment, name, getattr(body, name))
    if "amount" in fields and body.amount is not None:
        payment.amount = body.amount
    if "fx_rate" in fields and body.fx_rate is not None:
        payment.fx_rate = body.fx_rate
    if payment.kind is None or payment.currency is None:
        raise AppError(422, "validation_error", "Datos inválidos")
    if payment.due_date is None and payment.paid_on is None:
        raise AppError(422, "due_or_paid", "Indicá el vencimiento o la fecha en que se pagó")
    _apply_amount(db, ctx, payment, fields - {"fx_rate"} if body.fx_rate is None else fields)
    db.flush()
    _audit(
        db,
        ctx,
        "payment.paid" if "paid_on" in fields and payment.paid_on else "payment.updated",
        payment,
    )
    return event_payments(db, ctx, payment.event_id)


def delete(db: AppSession, ctx: TenantContext, payment_id: UUID) -> EventPaymentsOut:
    payment = _payment(db, ctx, payment_id)
    _require_write(ctx, PaymentDirection(payment.direction))
    _event(db, ctx, payment.event_id)
    if payment.paid_on is not None or payment.voided_at is not None:
        raise AppError(409, "payment_done", "Un pago ya hecho no se borra: anulalo con un motivo")
    event_id = payment.event_id
    _audit(db, ctx, "payment.deleted", payment)
    db.delete(payment)
    db.flush()
    return event_payments(db, ctx, event_id)


def void(
    db: AppSession, ctx: TenantContext, payment_id: UUID, body: PaymentVoid
) -> EventPaymentsOut:
    payment = _payment(db, ctx, payment_id)
    _require_write(ctx, PaymentDirection(payment.direction))
    if payment.voided_at is not None:
        raise AppError(409, "payment_voided", "Ese pago ya está anulado")
    payment.voided_at = utcnow()
    payment.void_reason = body.reason.strip()
    db.flush()
    _audit(db, ctx, "payment.voided", payment)
    return event_payments(db, ctx, payment.event_id)


def due(db: AppSession, ctx: TenantContext, direction: PaymentDirection) -> DuePaymentsOut:
    """Lo que falta pagar (o cobrar) en todos los eventos, por vencimiento."""
    if not _can_see(ctx, direction):
        raise AppError(403, "permission_denied", "No tenés permiso para esta acción")
    rows = db.execute(
        select(Payment, Event, Client.name)
        .join(Event, Event.id == Payment.event_id)
        .join(Client, Client.id == Event.client_id)
        .where(
            Payment.organization_id == ctx.organization_id,
            Payment.direction == direction.value,
            Payment.paid_on.is_(None),
            Payment.voided_at.is_(None),
            Event.deleted_at.is_(None),
        )
        .order_by(Payment.due_date.nulls_last(), Event.number)
    ).all()
    today = today_ar()
    names = _supplier_names(db, ctx, {p.supplier_id for p, _, _ in rows if p.supplier_id})
    items = []
    for payment, event, client_name in rows:
        base = _out(payment, names, today)
        counterparty = (
            client_name
            if direction is PaymentDirection.IN
            else (
                names.get(payment.supplier_id, NO_SUPPLIER) if payment.supplier_id else NO_SUPPLIER
            )
        )
        items.append(
            DuePayment(
                **base.model_dump(),
                event_number=event.number,
                event_name=event.name,
                counterparty=counterparty,
            )
        )
    return DuePaymentsOut(
        direction=direction,
        items=items,
        total=sum((i.amount_base for i in items), ZERO),
        overdue_total=sum((i.amount_base for i in items if i.overdue), ZERO),
    )


def client_collected(db: AppSession, ctx: TenantContext, event_id: UUID) -> Decimal:
    """Lo cobrado al cliente en el evento (en pesos, sin anulados)."""
    rows = list(
        db.scalars(
            select(Payment).where(
                Payment.organization_id == ctx.organization_id,
                Payment.event_id == event_id,
                Payment.direction == PaymentDirection.IN.value,
            )
        )
    )
    return _sum(rows, paid=True)
