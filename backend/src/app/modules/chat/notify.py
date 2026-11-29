"""Aviso al teléfono cuando alguien te menciona en el chat (en segundo plano)."""

import logging
from typing import Any
from uuid import UUID

from sqlalchemy import select

from app.core.db import DbContext, session_scope
from app.core.jobs import register
from app.modules.chat.models import ChatMessage
from app.modules.chat.service import preview
from app.modules.events import Event
from app.modules.identity import User
from app.modules.push import Message, send_to

log = logging.getLogger(__name__)


def mentions(organization_id: UUID, message_id: UUID, user_ids: set[UUID]) -> None:
    try:
        with session_scope(DbContext(organization_id=organization_id)) as db:
            row = db.execute(
                select(
                    ChatMessage.event_id,
                    ChatMessage.body,
                    ChatMessage.photo_document_id,
                    ChatMessage.audio_document_id,
                    User.name,
                )
                .join(User, User.id == ChatMessage.author_user_id)
                .where(
                    ChatMessage.id == message_id,
                    ChatMessage.organization_id == organization_id,
                    ChatMessage.deleted_at.is_(None),
                )
            ).first()
            if row is None:
                return
            where = "Equipo"
            if row.event_id is not None:
                event = db.execute(
                    select(Event.number, Event.name).where(
                        Event.id == row.event_id, Event.organization_id == organization_id
                    )
                ).first()
                where = f"#{event.number} {event.name}" if event else "un evento"
            channel = str(row.event_id) if row.event_id else "general"
            text = preview(row.body, row.photo_document_id, row.audio_document_id)
            send_to(
                db,
                user_ids,
                Message(
                    title=f"{row.name} te mencionó · {where}",
                    body=text,
                    url=f"/chat?canal={channel}",
                ),
            )
    except Exception:  # un aviso que falla no rompe nada
        log.exception("chat mention push failed")


def _mention_job(payload: dict[str, Any]) -> None:
    mentions(
        UUID(payload["organization_id"]),
        UUID(payload["message_id"]),
        {UUID(u) for u in payload["user_ids"]},
    )


register("chat.mention", _mention_job)
