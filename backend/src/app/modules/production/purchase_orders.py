"""Órdenes de compra a proveedores, armadas desde la lista de contratación del evento.

Una orden emitida es una foto (lo que se pidió, a qué precio, cuándo y dónde se entrega): no se
edita. Si hay que corregirla se anula con un motivo y se emite otra (queda el registro).
"""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import select

from app.core.counters import next_number
from app.core.db import AppSession
from app.core.errors import AppError, not_found
from app.core.security import utcnow
from app.modules.auth import TenantContext
from app.modules.catalog import primary_contacts
from app.modules.events import Event, EventStatus, get_event
from app.modules.identity import User
from app.modules.production import venues
from app.modules.production.models import EventSupplier, HireStatus, PurchaseOrder
from app.modules.production.schemas import (
    PurchaseOrderCancel,
    PurchaseOrderIn,
    PurchaseOrderItem,
    PurchaseOrderOut,
)
from app.modules.production.service import _audit

_LOCKED = {EventStatus.CLOSED, EventStatus.CANCELLED}


def _clean(value: str | None) -> str | None:
    return (value or "").strip() or None


def _default_place(db: AppSession, ctx: TenantContext, event: Event) -> str | None:
    sheet = venues.for_event(db, ctx, event.id).sheet
    parts = [event.venue, sheet.address if sheet else None, event.city]
    return ", ".join(p for p in dict.fromkeys(parts) if p) or None


def _out(
    db: AppSession, ctx: TenantContext, order: PurchaseOrder, event: Event
) -> PurchaseOrderOut:
    row = db.get(EventSupplier, order.event_supplier_id)
    contact = None
    if row is not None and row.supplier_id is not None:
        contact = primary_contacts(db, ctx, [row.supplier_id]).get(row.supplier_id)
    author = db.scalar(select(User.name).where(User.id == order.created_by)) or ""
    return PurchaseOrderOut(
        id=order.id,
        event_id=order.event_id,
        event_supplier_id=order.event_supplier_id,
        number=order.number,
        supplier_name=order.supplier_name,
        contact_name=contact.name if contact else None,
        contact_phone=contact.phone if contact else None,
        event_number=event.number,
        event_name=event.name,
        items=[PurchaseOrderItem.model_validate(i) for i in order.items],
        total=order.total,
        delivery_date=order.delivery_date,
        delivery_place=order.delivery_place,
        payment_terms=order.payment_terms,
        notes=order.notes,
        created_at=order.created_at,
        created_by_name=author,
        cancelled_at=order.cancelled_at,
        cancel_reason=order.cancel_reason,
    )


def create(
    db: AppSession, ctx: TenantContext, event_supplier_id: UUID, body: PurchaseOrderIn
) -> PurchaseOrderOut:
    row = db.execute(
        select(EventSupplier).where(
            EventSupplier.id == event_supplier_id,
            EventSupplier.organization_id == ctx.organization_id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise not_found()
    event = get_event(db, ctx, row.event_id)
    if EventStatus(event.status) in _LOCKED:
        raise AppError(409, "event_locked", "El evento está cerrado o cancelado")
    if row.status == HireStatus.CANCELLED.value:
        raise AppError(409, "supplier_cancelled", "Ese proveedor está cancelado en este evento")
    if row.supplier_id is None:
        raise AppError(409, "no_supplier", "Los ítems propios no llevan orden de compra")

    fields = body.model_fields_set
    delivery = (
        body.delivery_date
        if "delivery_date" in fields
        else (event.start_date - timedelta(days=event.setup_days) if event.start_date else None)
    )
    order = PurchaseOrder(
        organization_id=ctx.organization_id,
        event_id=event.id,
        event_supplier_id=row.id,
        number=next_number(db, ctx.organization_id, "purchase_order"),
        supplier_name=row.supplier_name or "",
        items=[
            {
                "name": i["name"],
                "quantity": i["quantity"],
                "unit_code": i["unit_code"],
                "days": i["days"],
                "cost_total": i["cost_total"],
            }
            for i in row.items
        ],
        total=body.total if body.total is not None else row.budgeted_cost,
        delivery_date=delivery,
        delivery_place=(
            _clean(body.delivery_place)
            if "delivery_place" in fields
            else _default_place(db, ctx, event)
        ),
        payment_terms=(
            _clean(body.payment_terms) if "payment_terms" in fields else row.payment_terms
        ),
        notes=_clean(body.notes),
        created_by=ctx.user_id,
    )
    db.add(order)
    db.flush()
    _audit(
        db,
        ctx,
        "purchase_order.created",
        event.id,
        after={"number": order.number, "supplier": order.supplier_name, "total": str(order.total)},
    )
    return _out(db, ctx, order, event)


def for_event(db: AppSession, ctx: TenantContext, event_id: UUID) -> list[PurchaseOrderOut]:
    event = get_event(db, ctx, event_id)
    orders = db.scalars(
        select(PurchaseOrder)
        .where(
            PurchaseOrder.organization_id == ctx.organization_id,
            PurchaseOrder.event_id == event.id,
        )
        .order_by(PurchaseOrder.number.desc())
    )
    return [_out(db, ctx, o, event) for o in orders]


def cancel(
    db: AppSession, ctx: TenantContext, order_id: UUID, body: PurchaseOrderCancel
) -> PurchaseOrderOut:
    order = db.execute(
        select(PurchaseOrder)
        .where(PurchaseOrder.id == order_id, PurchaseOrder.organization_id == ctx.organization_id)
        .with_for_update()
    ).scalar_one_or_none()
    if order is None:
        raise not_found()
    if order.cancelled_at is not None:
        raise AppError(409, "order_cancelled", "Esa orden ya está anulada")
    event = get_event(db, ctx, order.event_id)
    order.cancelled_at = utcnow()
    order.cancel_reason = body.reason.strip()
    db.flush()
    _audit(
        db,
        ctx,
        "purchase_order.cancelled",
        event.id,
        after={
            "number": order.number,
            "supplier": order.supplier_name,
            "reason": order.cancel_reason,
        },
    )
    return _out(db, ctx, order, event)
