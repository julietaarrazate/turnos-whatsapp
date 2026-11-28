"""Detalle para facturar: los datos del cliente y los importes de la propuesta aceptada, para
cargar la factura en ARCA (Handie no emite facturas). Lleva venta: solo quien ve márgenes."""

from pathlib import Path
from uuid import UUID

from sqlalchemy import select

from app.core.db import AppSession
from app.core.errors import AppError
from app.core.permissions import Permission
from app.modules.auth import TenantContext
from app.modules.clients import Client
from app.modules.events import get_event
from app.modules.finance import client_collected
from app.modules.printing import Branding, document, format_money, organization_header
from app.modules.proposals.models import Proposal, ProposalStatus
from app.modules.proposals.public_schemas import PublicSnapshot

TEMPLATES = Path(__file__).parent / "templates"
TAX_CONDITIONS = {"RI": "Responsable inscripto", "MONOTRIBUTO": "Monotributo", "EXENTO": "Exento"}


def billing_detail_pdf(db: AppSession, ctx: TenantContext, event_id: UUID) -> tuple[bytes, str]:
    if not ctx.can(Permission.MARGIN_VIEW):
        raise AppError(403, "permission_denied", "No tenés permiso para esta acción")
    event = get_event(db, ctx, event_id)
    proposal = None
    if event.accepted_budget_version_id:
        proposal = db.execute(
            select(Proposal)
            .where(
                Proposal.organization_id == ctx.organization_id,
                Proposal.budget_version_id == event.accepted_budget_version_id,
                Proposal.status == ProposalStatus.ACCEPTED.value,
            )
            .order_by(Proposal.number.desc())
            .limit(1)
        ).scalar_one_or_none()
    if proposal is None:
        raise AppError(
            409, "no_accepted_proposal", "El detalle sale de una propuesta aceptada por el cliente"
        )
    snapshot = PublicSnapshot.model_validate(proposal.public_snapshot)
    client = db.get(Client, event.client_id)
    lines = [{"title": s.title, "amount": s.total} for s in snapshot.sections]
    if not any(line["amount"] for line in lines):  # propuesta "solo total": un único concepto
        lines = [{"title": f"Producción integral: {event.name}", "amount": snapshot.totals.net}]
    pdf = document(
        "billing_detail.html",
        branding=Branding.model_validate(proposal.public_snapshot.get("branding") or {}),
        organization=organization_header(db, ctx.organization_id),
        folder=TEMPLATES,
        p=snapshot.model_dump(mode="json"),
        client={
            "name": client.name if client else "",
            "legal_name": client.legal_name if client else None,
            "tax_id": client.tax_id if client else None,
            "tax_condition": client.tax_condition if client else None,
            "address": client.address if client else None,
            "city": client.city if client else None,
        },
        event={"number": event.number, "name": event.name},
        lines=lines,
        collected=str(client_collected(db, ctx, event.id)),
        tax_conditions=TAX_CONDITIONS,
        money=lambda value: format_money(value, snapshot.currency),
    )
    return pdf, f"Detalle para facturar - Evento {event.number}.pdf"
