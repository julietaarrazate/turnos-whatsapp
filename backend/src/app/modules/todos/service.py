"""Pendientes sueltos: se anotan en un renglón, se tildan y no se olvidan.

Los ve quien lo anotó y a quien se lo asignaron; para cualquier otra persona (o de otra
organización) no existen: 404.
"""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.orm import aliased

from app.core.db import AppSession
from app.core.errors import AppError, not_found
from app.core.permissions import Permission
from app.core.security import utcnow
from app.modules.auth import TenantContext
from app.modules.catalog import today_ar
from app.modules.events import Event
from app.modules.identity import Membership, MembershipStatus, User
from app.modules.todos.models import Priority, Todo
from app.modules.todos.schemas import TodoEvent, TodoIn, TodoItem, TodoUpdate

_KEEP_DONE = timedelta(days=2)  # lo tildado se sigue viendo (tachado) un par de días
_RANK = {Priority.URGENT.value: 0, Priority.HIGH.value: 1, Priority.NORMAL.value: 2}


def _visible(ctx: TenantContext) -> tuple[ColumnElement[bool], ...]:
    return (
        Todo.organization_id == ctx.organization_id,
        or_(Todo.assignee_user_id == ctx.user_id, Todo.created_by == ctx.user_id),
    )


def _out(todo: Todo, event: Event | None, assignee: str, creator: str) -> TodoItem:
    today = today_ar()
    return TodoItem(
        id=todo.id,
        title=todo.title,
        notes=todo.notes,
        priority=Priority(todo.priority),
        due_date=todo.due_date,
        late=bool(todo.due_date and todo.due_date < today and todo.done_at is None),
        event=TodoEvent(id=event.id, number=event.number, name=event.name) if event else None,
        assignee_user_id=todo.assignee_user_id,
        assignee_name=assignee,
        created_by=todo.created_by,
        created_by_name=creator,
        done_at=todo.done_at,
    )


def _rows(db: AppSession, *where: ColumnElement[bool]) -> list[tuple[Todo, Event | None, str, str]]:
    assignee, creator = aliased(User), aliased(User)
    same_event = (Event.id == Todo.event_id) & (Event.organization_id == Todo.organization_id)
    rows = db.execute(
        select(Todo, Event, assignee.name, creator.name)
        .outerjoin(Event, same_event)
        .join(assignee, assignee.id == Todo.assignee_user_id)
        .join(creator, creator.id == Todo.created_by)
        .where(*where)
    ).all()
    return [(r[0], r[1], r[2], r[3]) for r in rows]


def list_todos(db: AppSession, ctx: TenantContext) -> list[TodoItem]:
    """Lo abierto y lo tildado hace poco. Primero lo atrasado, después por prioridad y fecha."""
    since = utcnow() - _KEEP_DONE
    rows = _rows(db, *_visible(ctx), or_(Todo.done_at.is_(None), Todo.done_at >= since))
    items = [_out(*row) for row in rows]
    far = today_ar() + timedelta(days=36500)
    items.sort(
        key=lambda t: (
            t.done_at is not None,
            not t.late,
            _RANK[t.priority.value],
            t.due_date or far,
            t.title.lower(),
        )
    )
    return items


def _get(db: AppSession, ctx: TenantContext, todo_id: UUID) -> TodoItem:
    rows = _rows(db, Todo.id == todo_id, *_visible(ctx))
    if not rows:
        raise not_found()
    return _out(*rows[0])


def _todo(db: AppSession, ctx: TenantContext, todo_id: UUID) -> Todo:
    todo = db.execute(
        select(Todo).where(Todo.id == todo_id, *_visible(ctx)).with_for_update()
    ).scalar_one_or_none()
    if todo is None:
        raise not_found()
    return todo


def _check_assignee(db: AppSession, ctx: TenantContext, user_id: UUID) -> None:
    if user_id == ctx.user_id:
        return
    # El taller anota para sí; asignarle algo a otra persona es del equipo de la oficina.
    if not ctx.can(Permission.ORG_VIEW):
        raise AppError(403, "forbidden", "Solo podés anotar pendientes para vos")
    member = db.execute(
        select(Membership.id).where(
            Membership.organization_id == ctx.organization_id,
            Membership.user_id == user_id,
            Membership.status == MembershipStatus.ACTIVE,
        )
    ).scalar_one_or_none()
    if member is None:
        raise AppError(422, "assignee_not_member", "La persona no es de la organización")


def _check_event(db: AppSession, ctx: TenantContext, event_id: UUID | None) -> None:
    if event_id is None:
        return
    found = db.execute(
        select(Event.id).where(
            Event.id == event_id,
            Event.organization_id == ctx.organization_id,
            Event.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if found is None:
        raise AppError(422, "event_not_found", "El evento no existe")


def create_todo(db: AppSession, ctx: TenantContext, body: TodoIn) -> TodoItem:
    assignee = body.assignee_user_id or ctx.user_id
    _check_assignee(db, ctx, assignee)
    _check_event(db, ctx, body.event_id)
    todo = Todo(
        organization_id=ctx.organization_id,
        title=body.title.strip(),
        notes=(body.notes or "").strip() or None,
        priority=body.priority.value,
        due_date=body.due_date,
        event_id=body.event_id,
        assignee_user_id=assignee,
        created_by=ctx.user_id,
    )
    db.add(todo)
    db.flush()
    return _get(db, ctx, todo.id)


def update_todo(db: AppSession, ctx: TenantContext, todo_id: UUID, body: TodoUpdate) -> TodoItem:
    todo = _todo(db, ctx, todo_id)
    fields = body.model_fields_set
    if "title" in fields and body.title:
        todo.title = body.title.strip()
    if "notes" in fields:
        todo.notes = (body.notes or "").strip() or None
    if "priority" in fields and body.priority:
        todo.priority = body.priority.value
    if "due_date" in fields:
        todo.due_date = body.due_date
    if "event_id" in fields:
        _check_event(db, ctx, body.event_id)
        todo.event_id = body.event_id
    if "assignee_user_id" in fields:
        assignee = body.assignee_user_id or ctx.user_id
        _check_assignee(db, ctx, assignee)
        todo.assignee_user_id = assignee
    if "done" in fields and body.done is not None:
        if body.done and todo.done_at is None:
            todo.done_at, todo.done_by = utcnow(), ctx.user_id
        elif not body.done:
            todo.done_at, todo.done_by = None, None
    db.flush()
    return _get(db, ctx, todo.id)


def delete_todo(db: AppSession, ctx: TenantContext, todo_id: UUID) -> None:
    todo = _todo(db, ctx, todo_id)
    if todo.created_by != ctx.user_id:
        raise AppError(403, "forbidden", "Solo quien lo anotó puede borrarlo")
    db.delete(todo)
    db.flush()
