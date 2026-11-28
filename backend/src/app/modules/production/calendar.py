"""Calendario: eventos (con armado y desarme), tareas y piezas con fecha, en un rango de días.

Sin plata: sirve para ver de un vistazo qué se pisa con qué.
"""

from datetime import date, timedelta

from sqlalchemy import func, select

from app.core.db import AppSession
from app.core.errors import AppError
from app.modules.auth import TenantContext
from app.modules.clients import Client
from app.modules.events import Event, EventStatus
from app.modules.identity import User
from app.modules.production.models import EventPiece, PieceStatus, ProductionTask, TaskStatus
from app.modules.production.schemas import (
    CalendarEvent,
    CalendarOut,
    CalendarPiece,
    CalendarTask,
)

MAX_RANGE_DAYS = 100
_HIDDEN = (EventStatus.LOST.value, EventStatus.CANCELLED.value)


def calendar(db: AppSession, ctx: TenantContext, start: date, end: date) -> CalendarOut:
    if end < start or (end - start).days > MAX_RANGE_DAYS:
        raise AppError(
            422, "invalid_range", f"El rango tiene que ser de hasta {MAX_RANGE_DAYS} días"
        )

    # Ocupación de un evento: desde el primer día de armado hasta el último de desarme.
    last_day = func.coalesce(Event.end_date, Event.start_date)
    occupied_from = Event.start_date - Event.setup_days
    occupied_to = last_day + Event.teardown_days
    rows = db.execute(
        select(Event, Client.name)
        .join(Client, Client.id == Event.client_id)
        .where(
            Event.organization_id == ctx.organization_id,
            Event.deleted_at.is_(None),
            Event.status.not_in(_HIDDEN),
            Event.start_date.is_not(None),
            occupied_from <= end,
            occupied_to >= start,
        )
        .order_by(Event.start_date, Event.number)
    ).all()
    events = []
    for event, client_name in rows:
        if event.start_date is None:  # filtrado en la consulta; acá solo para el tipo
            continue
        event_end = event.end_date or event.start_date
        events.append(
            CalendarEvent(
                id=event.id,
                number=event.number,
                name=event.name,
                client_name=client_name,
                status=EventStatus(event.status),
                setup_from=event.start_date - timedelta(days=event.setup_days),
                start_date=event.start_date,
                end_date=event_end,
                teardown_to=event_end + timedelta(days=event.teardown_days),
            )
        )

    live = (
        Event.organization_id == ctx.organization_id,
        Event.deleted_at.is_(None),
        Event.status.not_in((*_HIDDEN, EventStatus.CLOSED.value)),
    )
    task_rows = db.execute(
        select(ProductionTask, Event, User.name)
        .join(Event, Event.id == ProductionTask.event_id)
        .outerjoin(User, User.id == ProductionTask.assignee_user_id)
        .where(
            *live,
            ProductionTask.due_date.between(start, end),
            ProductionTask.status != TaskStatus.DONE.value,
        )
        .order_by(ProductionTask.due_date, ProductionTask.sort)
    ).all()
    piece_rows = db.execute(
        select(EventPiece, Event, User.name)
        .join(Event, Event.id == EventPiece.event_id)
        .outerjoin(User, User.id == EventPiece.assignee_user_id)
        .where(
            *live,
            EventPiece.due_date.between(start, end),
            EventPiece.status != PieceStatus.MOUNTED.value,
        )
        .order_by(EventPiece.due_date, EventPiece.sort)
    ).all()
    return CalendarOut(
        events=events,
        tasks=[
            CalendarTask(
                id=t.id,
                title=t.title,
                due_date=t.due_date,
                assignee_name=name,
                event_id=e.id,
                event_number=e.number,
                event_name=e.name,
            )
            for t, e, name in task_rows
        ],
        pieces=[
            CalendarPiece(
                id=p.id,
                name=p.name,
                status=PieceStatus(p.status),
                due_date=p.due_date,
                assignee_name=name,
                event_id=e.id,
                event_number=e.number,
                event_name=e.name,
            )
            for p, e, name in piece_rows
        ],
    )
