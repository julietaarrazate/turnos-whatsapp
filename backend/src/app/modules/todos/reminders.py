"""Recordatorios al teléfono: que el sistema avise cuando uno se está olvidando de algo.

- Resumen de la mañana (desde las 8, una vez por día y por persona): lo atrasado, lo de hoy, lo
  urgente y, para quien maneja producción, los montajes de los próximos días con tareas sin hacer.
- Cuando alguien te pasa un pendiente.

El resumen lo dispara una llamada programada y gratuita (GitHub Actions, todos los días a las
8): ``POST /api/v1/reminders/run``. No hace falta clave: no devuelve nada y cada persona recibe a
lo sumo un resumen por día, así que llamarla de más no molesta a nadie.
"""

import logging
from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.core.db import AppSession, DbContext, session_scope
from app.core.jobs import register
from app.core.permissions import ROLE_PERMISSIONS, Permission
from app.modules.catalog import today_ar
from app.modules.identity import Membership, MembershipStatus, Organization, User
from app.modules.production import MountSoon, mounts_with_open_tasks, open_tasks_by_assignee
from app.modules.push import Message, send_to, with_devices
from app.modules.todos.models import Priority, ReminderLog, Todo

log = logging.getLogger(__name__)

AR = ZoneInfo("America/Argentina/Buenos_Aires")
FIRST_HOUR, LAST_HOUR = 8, 21  # fuera de ese horario no se manda el resumen
DAILY = "DAILY"
_PRODUCTION_ROLES = {
    role.value for role, perms in ROLE_PERMISSIONS.items() if Permission.PRODUCTION_MANAGE in perms
}


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _when(days: int) -> str:
    return "hoy" if days == 0 else ("mañana" if days == 1 else f"en {days} días")


def daily_text(late: int, today: int, urgent: int, mounts: list[MountSoon]) -> str | None:
    """El texto del resumen, o None si no hay nada que avisar."""
    parts = []
    if late:
        parts.append(_plural(late, "atrasado", "atrasados"))
    if today:
        parts.append(f"{today} para hoy")
    if urgent:
        parts.append(_plural(urgent, "urgente", "urgentes"))
    lines = [" · ".join(parts)] if parts else []
    for m in mounts[:2]:
        lines.append(
            f"Montaje de #{m.number} {m.name} {_when(m.days_left)}: "
            f"{_plural(m.open_tasks, 'tarea sin hacer', 'tareas sin hacer')}"
        )
    return "\n".join(lines) or None


def _claim(db: AppSession, organization_id: UUID, user_id: UUID, day: object) -> bool:
    """Anota que hoy ya se le mandó. False si otro llamado se adelantó."""
    inserted = db.execute(
        insert(ReminderLog)
        .values(organization_id=organization_id, user_id=user_id, kind=DAILY, day=day)
        .on_conflict_do_nothing()
        .returning(ReminderLog.id)
    ).scalar_one_or_none()
    return inserted is not None


def _daily_for_org(db: AppSession, organization_id: UUID) -> int:
    today = today_ar()
    members = dict(
        db.execute(
            select(Membership.user_id, Membership.role).where(
                Membership.organization_id == organization_id,
                Membership.status == MembershipStatus.ACTIVE.value,
            )
        ).all()
    )
    recipients = with_devices(db, set(members))
    if not recipients:
        return 0
    already = set(
        db.execute(
            select(ReminderLog.user_id).where(
                ReminderLog.organization_id == organization_id,
                ReminderLog.kind == DAILY,
                ReminderLog.day == today,
            )
        ).scalars()
    )
    recipients -= already
    if not recipients:
        return 0
    open_todo = (Todo.organization_id == organization_id, Todo.done_at.is_(None))
    todo_counts = {
        uid: (late, due, urgent)
        for uid, late, due, urgent in db.execute(
            select(
                Todo.assignee_user_id,
                func.count().filter(Todo.due_date < today),
                func.count().filter(Todo.due_date == today),
                func.count().filter(
                    Todo.priority == Priority.URGENT.value,
                    (Todo.due_date.is_(None)) | (Todo.due_date <= today + timedelta(days=1)),
                ),
            )
            .where(*open_todo, Todo.assignee_user_id.in_(recipients))
            .group_by(Todo.assignee_user_id)
        ).all()
    }
    tasks = open_tasks_by_assignee(db, organization_id, today)
    mounts = mounts_with_open_tasks(db, organization_id, today)
    sent = 0
    for user_id in recipients:
        late, due, urgent = todo_counts.get(user_id, (0, 0, 0))
        load = tasks.get(user_id)
        if load:
            late, due = late + load.late, due + load.today
        mine = mounts if members.get(user_id) in _PRODUCTION_ROLES else []
        text = daily_text(late, due, urgent, mine)
        if text is None or not _claim(db, organization_id, user_id, today):
            continue
        message = Message(title="Tus pendientes de hoy", body=text, url="/my-work")
        sent += send_to(db, {user_id}, message)
    return sent


def run_daily(now: datetime | None = None) -> int:
    """El resumen de la mañana para todas las organizaciones activas."""
    local = (now or datetime.now(AR)).astimezone(AR)
    if not FIRST_HOUR <= local.hour < LAST_HOUR:
        return 0
    # Solo la lista de organizaciones (como el panel de la plataforma); los datos de cada una se
    # leen después entrando a su contexto.
    with session_scope(DbContext(platform_admin=True)) as db:
        organizations = list(
            db.execute(
                select(Organization.id).where(
                    Organization.suspended_at.is_(None), Organization.pending_approval.is_(False)
                )
            ).scalars()
        )
    sent = 0
    for organization_id in organizations:
        try:
            with session_scope(DbContext(organization_id=organization_id)) as db:
                sent += _daily_for_org(db, organization_id)
        except Exception:  # una organización con problemas no frena a las demás
            log.exception("daily reminder failed")
    return sent


def _assigned_job(payload: dict[str, str]) -> None:
    notify_assigned(UUID(payload["organization_id"]), UUID(payload["todo_id"]))


def notify_assigned(organization_id: UUID, todo_id: UUID) -> None:
    """Aviso a quien le pasaron un pendiente (en segundo plano, después de guardar)."""
    try:
        with session_scope(DbContext(organization_id=organization_id)) as db:
            row = db.execute(
                select(Todo.title, Todo.priority, Todo.assignee_user_id, User.name)
                .join(User, User.id == Todo.created_by)
                .where(Todo.id == todo_id, Todo.organization_id == organization_id)
            ).first()
            if row is None:
                return
            title, priority, assignee, author = row
            urgent = "🔴 " if priority == Priority.URGENT.value else ""
            message = Message(
                title=f"{author} te pasó un pendiente", body=f"{urgent}{title}", url="/my-work"
            )
            send_to(db, {assignee}, message)
    except Exception:  # un aviso que falla no rompe nada
        log.exception("todo assignment push failed")


register("todo.assigned", _assigned_job)
