from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey, Index, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from app.core.db import Base, IdMixin, tenant_fk, tenant_unique


class ChatMessage(IdMixin, Base):
    """Un mensaje del chat interno. ``event_id`` vacío = el chat general del equipo."""

    __tablename__ = "chat_messages"
    __table_args__ = (
        tenant_unique(),
        tenant_fk("event_id", "events"),
        tenant_fk("photo_document_id", "documents"),
        tenant_fk("audio_document_id", "documents"),
        Index("ix_chat_messages_channel", "organization_id", "event_id", "created_at"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT")
    )
    event_id: Mapped[UUID | None]
    author_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    # A quiénes se mencionó con @ (les llega un aviso al teléfono).
    mentions: Mapped[list[UUID]] = mapped_column(ARRAY(Uuid), default=list, server_default="{}")
    photo_document_id: Mapped[UUID | None]
    audio_document_id: Mapped[UUID | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # Borrado por su autor en los primeros minutos: queda el lugar, sin el texto.
    deleted_at: Mapped[datetime | None]


class ChatRead(IdMixin, Base):
    """Hasta cuándo leyó cada persona cada chat (para los "sin leer")."""

    __tablename__ = "chat_reads"
    __table_args__ = (
        tenant_unique(),
        tenant_fk("event_id", "events"),
        UniqueConstraint(
            "organization_id", "user_id", "event_id", postgresql_nulls_not_distinct=True
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT")
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    event_id: Mapped[UUID | None]
    last_read_at: Mapped[datetime]
