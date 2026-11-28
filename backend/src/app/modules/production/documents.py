"""Documentos de producción en PDF, con la plantilla de la productora: la orden de compra y la
hoja de ruta (esta última sin plata: se manda al equipo)."""

from datetime import timedelta
from pathlib import Path
from uuid import UUID

from sqlalchemy import select

from app.core.db import AppSession
from app.core.errors import not_found
from app.modules.auth import TenantContext
from app.modules.events import event_out, get_event
from app.modules.printing import (
    branding_for,
    document,
    format_day,
    format_money,
    organization_header,
)
from app.modules.production import pieces as pieces_service
from app.modules.production import purchase_orders, service, venues
from app.modules.production.models import HireStatus, PieceStatus, PurchaseOrder, TaskStatus

TEMPLATES = Path(__file__).parent / "templates"
PIECE_LABELS = {
    PieceStatus.DESIGN: "Pendiente diseño",
    PieceStatus.TO_BUY: "A comprar",
    PieceStatus.IN_WORKSHOP: "En taller",
    PieceStatus.READY: "Listo para carga",
    PieceStatus.MOUNTED: "Montado",
}


def purchase_order_pdf(db: AppSession, ctx: TenantContext, order_id: UUID) -> tuple[bytes, str]:
    order = db.execute(
        select(PurchaseOrder).where(
            PurchaseOrder.id == order_id, PurchaseOrder.organization_id == ctx.organization_id
        )
    ).scalar_one_or_none()
    if order is None:
        raise not_found()
    out = next(o for o in purchase_orders.for_event(db, ctx, order.event_id) if o.id == order.id)
    pdf = document(
        "purchase_order.html",
        branding=branding_for(db, ctx.organization_id),
        organization=organization_header(db, ctx.organization_id),
        folder=TEMPLATES,
        o=out.model_dump(mode="json"),
        money=format_money,
    )
    return pdf, f"Orden de compra {order.number} - {order.supplier_name}.pdf"


def _range(start: object, end: object) -> str:
    first, last = format_day(start), format_day(end)  # type: ignore[arg-type]
    return first if first == last else f"{first} al {last}"


def run_sheet_pdf(db: AppSession, ctx: TenantContext, event_id: UUID) -> tuple[bytes, str]:
    event = get_event(db, ctx, event_id)
    detail = event_out(db, ctx, event)
    dates: dict[str, str | None] = {"setup": None, "event": None, "teardown": None}
    if event.start_date:
        end = event.end_date or event.start_date
        if event.setup_days:
            dates["setup"] = _range(
                event.start_date - timedelta(days=event.setup_days),
                event.start_date - timedelta(days=1),
            )
        dates["event"] = _range(event.start_date, end)
        if event.teardown_days:
            dates["teardown"] = _range(
                end + timedelta(days=1), end + timedelta(days=event.teardown_days)
            )
    production = service.production(db, ctx, event_id)
    suppliers = [
        s.model_dump(mode="json", exclude={"budgeted_cost"})
        for s in production.suppliers
        if s.status != HireStatus.CANCELLED
    ]
    for s in suppliers:  # la hoja de ruta va al equipo: nunca costos
        for item in s["items"]:
            item.pop("cost_total", None)
    pieces = [
        {**p.model_dump(mode="json"), "status_label": PIECE_LABELS[p.status]}
        for p in pieces_service.list_pieces(db, ctx, event_id).pieces
        if p.status != PieceStatus.MOUNTED
    ]
    tasks = [t.model_dump(mode="json") for t in production.tasks if t.status != TaskStatus.DONE]
    sheet = venues.for_event(db, ctx, event_id).sheet
    pdf = document(
        "run_sheet.html",
        branding=branding_for(db, ctx.organization_id),
        organization=organization_header(db, ctx.organization_id),
        folder=TEMPLATES,
        e=detail.model_dump(mode="json"),
        dates=dates,
        place=", ".join(p for p in (event.venue, event.city) if p),
        sheet=sheet.model_dump(mode="json") if sheet else None,
        suppliers=suppliers,
        pieces=pieces,
        tasks=tasks,
    )
    return pdf, f"Hoja de ruta - Evento {event.number}.pdf"
