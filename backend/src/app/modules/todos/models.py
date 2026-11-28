from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin, tenant_fk, tenant_unique
from app.core.enums import check_in


class Priority(StrEnum):
    URGENT = "URGENT"
    HIGH = "HIGH"  # importante
    NORMAL = "NORMAL"


class Todo(IdMixin, TimestampMixin, Base):
    """Un pendiente suelto: "llamar al contador", "pedir la OC". Con o sin evento, para uno
    mismo o para alguien del equipo. Lo ven quien lo anotó y a quien se lo asignaron."""

    __tablename__ = "todos"
    __table_args__ = (
        tenant_unique(),
        tenant_fk("event_id", "events"),
        CheckConstraint(check_in("priority", Priority), name="priority"),
        Index("ix_todos_open_by_assignee", "organization_id", "assignee_user_id", "done_at"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT")
    )
    title: Mapped[str] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(10), default=Priority.NORMAL.value)
    due_date: Mapped[date | None]
    event_id: Mapped[UUID | None]
    assignee_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    done_at: Mapped[datetime | None]
    done_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))


class ReminderLog(IdMixin, Base):
    """Qué recordatorio ya se le mandó a quién y qué día: el resumen de la mañana sale una sola
    vez aunque lo pidan varias veces (append-only)."""

    __tablename__ = "reminder_log"
    __table_args__ = (
        tenant_unique(),
        UniqueConstraint("organization_id", "user_id", "kind", "day"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT")
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(20))
    day: Mapped[date]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
