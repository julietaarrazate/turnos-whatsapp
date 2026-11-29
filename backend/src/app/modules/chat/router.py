from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.db import DbSession
from app.core.jobs import enqueue
from app.core.permissions import Permission
from app.modules.auth import TenantContext, require
from app.modules.chat import service  # notify registra su tarea en la cola
from app.modules.chat.schemas import ChannelsOut, MessageIn, MessageOut, MessagePage, Person, ReadIn

router = APIRouter(prefix="/api/v1/chat", tags=["chat"])

# Todos los que tienen "Mis tareas" pueden charlar; qué chats ve cada uno lo decide el servicio.
Member = Annotated[TenantContext, Depends(require(Permission.WORK_OWN))]


@router.get("/channels")
def list_channels(ctx: Member, db: DbSession) -> ChannelsOut:
    """Los chats que ve cada persona, con los sin leer y el último mensaje."""
    return service.channels(db, ctx)


@router.get("/messages")
def list_messages(
    ctx: Member,
    db: DbSession,
    event_id: UUID | None = None,
    before: Annotated[UUID | None, Query(description="Para traer los anteriores")] = None,
) -> MessagePage:
    """Los últimos mensajes de un chat (sin evento = general)."""
    return service.list_messages(db, ctx, event_id, before)


@router.post("/messages", status_code=status.HTTP_201_CREATED)
def post_message(body: MessageIn, ctx: Member, db: DbSession) -> MessageOut:
    """Mandar un mensaje. A quienes se menciona con @ les llega un aviso al teléfono."""
    message, mentioned = service.post_message(db, ctx, body)
    if mentioned:
        enqueue(
            db,
            "chat.mention",
            {
                "organization_id": str(ctx.organization_id),
                "message_id": str(message.id),
                "user_ids": [str(u) for u in mentioned],
            },
        )
    return message


@router.delete("/messages/{message_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_message(message_id: UUID, ctx: Member, db: DbSession) -> None:
    """Borrar un mensaje propio en los primeros 5 minutos."""
    service.delete_message(db, ctx, message_id)


@router.post("/read", status_code=status.HTTP_204_NO_CONTENT)
def mark_read(body: ReadIn, ctx: Member, db: DbSession) -> None:
    service.mark_read(db, ctx, body.event_id)


@router.get("/people")
def list_people(ctx: Member, db: DbSession, event_id: UUID | None = None) -> list[Person]:
    """A quién se puede mencionar en este chat."""
    return service.people(db, ctx, event_id)


_FILE: dict[int | str, dict[str, Any]] = {
    200: {"content": {"image/jpeg": {}, "image/png": {}, "audio/webm": {}, "audio/mp4": {}}}
}


@router.get("/messages/{message_id}/photo", response_class=Response, responses=_FILE)
def message_photo(message_id: UUID, ctx: Member, db: DbSession) -> Response:
    """La foto de un mensaje (para quien ve ese chat)."""
    return service.attachment(db, ctx, message_id, "photo")


@router.get("/messages/{message_id}/audio", response_class=Response, responses=_FILE)
def message_audio(message_id: UUID, ctx: Member, db: DbSession) -> Response:
    """La nota de voz de un mensaje (para quien ve ese chat)."""
    return service.attachment(db, ctx, message_id, "audio")
