from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status

from app.core.db import DbSession
from app.core.permissions import Permission
from app.modules.auth import TenantContext, require
from app.modules.chat import notify, service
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
def post_message(
    body: MessageIn, ctx: Member, db: DbSession, background: BackgroundTasks
) -> MessageOut:
    """Mandar un mensaje. A quienes se menciona con @ les llega un aviso al teléfono."""
    message, mentioned = service.post_message(db, ctx, body)
    if mentioned:
        background.add_task(notify.mentions, ctx.organization_id, message.id, mentioned)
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
