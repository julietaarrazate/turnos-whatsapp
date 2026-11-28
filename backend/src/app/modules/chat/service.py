"""Chat interno: uno por evento y uno general del equipo.

Quién ve qué:
- La oficina (quien ve la organización) ve el chat general y el de cualquier evento.
- El taller ve solo los chats de los eventos donde tiene una pieza o una tarea asignada; para
  el resto (y el general) no existen: 404.
"""

from datetime import timedelta
from uuid import UUID

from fastapi import Response
from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on, insert

from app.core.db import AppSession
from app.core.errors import AppError, not_found
from app.core.permissions import Permission
from app.core.security import utcnow
from app.modules.auth import TenantContext
from app.modules.chat.models import ChatMessage, ChatRead
from app.modules.chat.schemas import (
    ChannelOut,
    ChannelsOut,
    LastMessage,
    MessageIn,
    MessageOut,
    MessagePage,
    Person,
)
from app.modules.documents import (
    DocumentKind,
    DocumentUploadIn,
    file_response,
    get_document,
    upload_audio,
    upload_image,
)
from app.modules.events import Event, EventStatus
from app.modules.identity import Membership, MembershipStatus, User
from app.modules.production import assigned_event_ids

GENERAL = "Equipo"
DELETE_WINDOW = timedelta(minutes=5)
PAGE = 50
RECENT = timedelta(days=90)  # eventos con charla reciente aparecen en la lista
_LIVE = (EventStatus.APPROVED.value, EventStatus.IN_PRODUCTION.value)


def _office(ctx: TenantContext) -> bool:
    return ctx.can(Permission.ORG_VIEW)


def _visible_events(db: AppSession, ctx: TenantContext) -> set[UUID] | None:
    """None = todos (oficina); si no, los eventos asignados (taller)."""
    if _office(ctx):
        return None
    return assigned_event_ids(db, ctx.organization_id, ctx.user_id)


def check_channel(db: AppSession, ctx: TenantContext, event_id: UUID | None) -> None:
    if event_id is None:
        if not _office(ctx):
            raise not_found()
        return
    exists = db.execute(
        select(Event.id).where(
            Event.id == event_id,
            Event.organization_id == ctx.organization_id,
            Event.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if exists is None:
        raise not_found()
    allowed = _visible_events(db, ctx)
    if allowed is not None and event_id not in allowed:
        raise not_found()


def _same_channel(event_id: UUID | None) -> ColumnElement[bool]:
    return ChatMessage.event_id.is_(None) if event_id is None else ChatMessage.event_id == event_id


def _names(db: AppSession, ids: set[UUID]) -> dict[UUID, str]:
    if not ids:
        return {}
    rows = db.execute(select(User.id, User.name).where(User.id.in_(ids))).all()
    return {row[0]: row[1] for row in rows}


def _out(message: ChatMessage, names: dict[UUID, str], me: UUID) -> MessageOut:
    deleted = message.deleted_at is not None
    mine = message.author_user_id == me
    return MessageOut(
        id=message.id,
        event_id=message.event_id,
        author_user_id=message.author_user_id,
        author_name=names.get(message.author_user_id, "Alguien"),
        body=None if deleted else message.body,
        mentions=[]
        if deleted
        else [Person(user_id=u, name=names[u]) for u in message.mentions if u in names],
        has_photo=not deleted and message.photo_document_id is not None,
        has_audio=not deleted and message.audio_document_id is not None,
        created_at=message.created_at,
        mine=mine,
        can_delete=mine and not deleted and utcnow() - message.created_at < DELETE_WINDOW,
    )


def list_messages(
    db: AppSession, ctx: TenantContext, event_id: UUID | None, before: UUID | None
) -> MessagePage:
    check_channel(db, ctx, event_id)
    query = select(ChatMessage).where(
        ChatMessage.organization_id == ctx.organization_id, _same_channel(event_id)
    )
    if before is not None:
        pivot = db.execute(
            select(ChatMessage.created_at, ChatMessage.id).where(
                ChatMessage.id == before, ChatMessage.organization_id == ctx.organization_id
            )
        ).first()
        if pivot is not None:
            query = query.where(
                or_(
                    ChatMessage.created_at < pivot.created_at,
                    and_(ChatMessage.created_at == pivot.created_at, ChatMessage.id < pivot.id),
                )
            )
    rows = list(
        db.execute(
            query.order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).limit(PAGE + 1)
        ).scalars()
    )
    has_more = len(rows) > PAGE
    rows = rows[:PAGE][::-1]
    ids = {m.author_user_id for m in rows} | {u for m in rows for u in m.mentions}
    names = _names(db, ids)
    return MessagePage(items=[_out(m, names, ctx.user_id) for m in rows], has_more=has_more)


def people(db: AppSession, ctx: TenantContext, event_id: UUID | None) -> list[Person]:
    """A quién se puede mencionar en este chat: quienes lo ven, menos uno mismo."""
    check_channel(db, ctx, event_id)
    rows = db.execute(
        select(Membership.user_id, Membership.role, User.name)
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.organization_id == ctx.organization_id,
            Membership.status == MembershipStatus.ACTIVE.value,
            Membership.user_id != ctx.user_id,
        )
        .order_by(User.name)
    ).all()
    out = []
    for user_id, role, name in rows:
        if _sees(db, ctx, user_id, role, event_id):
            out.append(Person(user_id=user_id, name=name))
    return out


def _sees(
    db: AppSession, ctx: TenantContext, user_id: UUID, role: str, event_id: UUID | None
) -> bool:
    from app.core.enums import Role  # noqa: PLC0415
    from app.core.permissions import ROLE_PERMISSIONS  # noqa: PLC0415

    if Permission.ORG_VIEW in ROLE_PERMISSIONS[Role(role)]:
        return True
    return event_id is not None and event_id in assigned_event_ids(db, ctx.organization_id, user_id)


def mark_read(db: AppSession, ctx: TenantContext, event_id: UUID | None) -> None:
    check_channel(db, ctx, event_id)
    now = utcnow()
    db.execute(
        insert(ChatRead)
        .values(
            organization_id=ctx.organization_id,
            user_id=ctx.user_id,
            event_id=event_id,
            last_read_at=now,
        )
        .on_conflict_do_update(
            index_elements=["organization_id", "user_id", "event_id"],
            set_={"last_read_at": now},
        )
    )


def post_message(
    db: AppSession, ctx: TenantContext, body: MessageIn
) -> tuple[MessageOut, set[UUID]]:
    """Guarda el mensaje. Devuelve también a quiénes avisar (los mencionados que lo ven)."""
    check_channel(db, ctx, body.event_id)
    text = body.body.strip()
    if not text and body.photo is None and body.audio is None:
        raise AppError(422, "empty_message", "Escribí algo o mandá una foto o un audio")
    allowed = {p.user_id for p in people(db, ctx, body.event_id)}
    mentions = [u for u in dict.fromkeys(body.mentions) if u in allowed]
    photo_id = audio_id = None
    if body.photo is not None:
        upload = DocumentUploadIn(filename=body.photo.filename, file_base64=body.photo.file_base64)
        photo_id = upload_image(db, ctx, DocumentKind.CHAT_PHOTO, upload).id
    if body.audio is not None:
        voice = DocumentUploadIn(filename=body.audio.filename, file_base64=body.audio.file_base64)
        audio_id = upload_audio(db, ctx, DocumentKind.CHAT_AUDIO, voice).id
    message = ChatMessage(
        organization_id=ctx.organization_id,
        event_id=body.event_id,
        author_user_id=ctx.user_id,
        body=text,
        mentions=mentions,
        photo_document_id=photo_id,
        audio_document_id=audio_id,
    )
    db.add(message)
    db.flush()
    mark_read(db, ctx, body.event_id)
    db.refresh(message)
    names = _names(db, {ctx.user_id, *mentions})
    return _out(message, names, ctx.user_id), set(mentions)


def delete_message(db: AppSession, ctx: TenantContext, message_id: UUID) -> None:
    message = db.execute(
        select(ChatMessage)
        .where(ChatMessage.id == message_id, ChatMessage.organization_id == ctx.organization_id)
        .with_for_update()
    ).scalar_one_or_none()
    if message is None:
        raise not_found()
    check_channel(db, ctx, message.event_id)
    if message.author_user_id != ctx.user_id:
        raise AppError(403, "forbidden", "Solo podés borrar tus mensajes")
    if message.deleted_at is not None:
        return
    if utcnow() - message.created_at >= DELETE_WINDOW:
        raise AppError(409, "too_late", "Pasaron más de 5 minutos: el mensaje queda")
    message.deleted_at = utcnow()
    message.body = ""
    message.mentions = []
    db.flush()


def channels(db: AppSession, ctx: TenantContext) -> ChannelsOut:
    org, me = ctx.organization_id, ctx.user_id
    allowed = _visible_events(db, ctx)
    # Qué eventos aparecen: los asignados (taller) o los activos y los con charla reciente.
    if allowed is None:
        recent = set(
            db.execute(
                select(ChatMessage.event_id)
                .where(
                    ChatMessage.organization_id == org,
                    ChatMessage.event_id.is_not(None),
                    ChatMessage.created_at >= utcnow() - RECENT,
                )
                .distinct()
            ).scalars()
        )
        live = set(
            db.execute(
                select(Event.id).where(
                    Event.organization_id == org,
                    Event.deleted_at.is_(None),
                    Event.status.in_(_LIVE),
                )
            ).scalars()
        )
        event_ids = {e for e in recent | live if e is not None}
    else:
        event_ids = allowed
    events = {
        row.id: row
        for row in db.execute(
            select(Event.id, Event.number, Event.name).where(
                Event.organization_id == org,
                Event.deleted_at.is_(None),
                Event.id.in_(event_ids or {UUID(int=0)}),
            )
        ).all()
    }
    channel_filter: ColumnElement[bool] = ChatMessage.event_id.in_(events.keys() or {UUID(int=0)})
    if allowed is None:
        channel_filter = or_(ChatMessage.event_id.is_(None), channel_filter)

    unread_cond = and_(
        ChatMessage.author_user_id != me,
        ChatMessage.deleted_at.is_(None),
        or_(ChatRead.last_read_at.is_(None), ChatMessage.created_at > ChatRead.last_read_at),
    )
    counts = {
        event_id: (unread, bool(mentioned))
        for event_id, unread, mentioned in db.execute(
            select(
                ChatMessage.event_id,
                func.count().filter(unread_cond),
                func.bool_or(and_(unread_cond, ChatMessage.mentions.contains([me]))),
            )
            .outerjoin(
                ChatRead,
                and_(
                    ChatRead.organization_id == org,
                    ChatRead.user_id == me,
                    ChatRead.event_id.is_not_distinct_from(ChatMessage.event_id),
                ),
            )
            .where(ChatMessage.organization_id == org, channel_filter)
            .group_by(ChatMessage.event_id)
        ).all()
    }
    last_rows = db.execute(
        select(
            ChatMessage.event_id,
            ChatMessage.body,
            ChatMessage.deleted_at,
            ChatMessage.created_at,
            ChatMessage.photo_document_id,
            ChatMessage.audio_document_id,
            User.name,
        )
        .join(User, User.id == ChatMessage.author_user_id)
        .where(ChatMessage.organization_id == org, channel_filter)
        .order_by(ChatMessage.event_id, ChatMessage.created_at.desc())
        .ext(distinct_on(ChatMessage.event_id))
    ).all()
    last = {
        row.event_id: LastMessage(
            author_name=row.name,
            body=None
            if row.deleted_at
            else preview(row.body, row.photo_document_id, row.audio_document_id),
            created_at=row.created_at,
        )
        for row in last_rows
    }

    def channel(event_id: UUID | None) -> ChannelOut:
        unread, mentioned = counts.get(event_id, (0, False))
        event = events.get(event_id) if event_id else None
        return ChannelOut(
            event_id=event_id,
            number=event.number if event else None,
            name=event.name if event else GENERAL,
            unread=unread,
            mentioned=mentioned,
            last=last.get(event_id),
        )

    items = [channel(e) for e in events]
    items.sort(
        key=lambda c: (
            c.last is None,
            -(c.last.created_at.timestamp() if c.last else 0),
            c.number or 0,
        )
    )
    if allowed is None:
        items.insert(0, channel(None))
    return ChannelsOut(channels=items, unread=sum(c.unread for c in items))


def preview(body: str, photo: object, audio: object) -> str:
    """El texto corto de un mensaje (lista de chats, avisos): con foto o audio se nota."""
    if body:
        return body if len(body) <= 140 else body[:139] + "…"
    return "📷 Foto" if photo is not None else ("🎤 Nota de voz" if audio is not None else "")


def attachment(db: AppSession, ctx: TenantContext, message_id: UUID, kind: str) -> Response:
    """La foto o el audio de un mensaje, para quien ve ese chat."""
    message = db.execute(
        select(ChatMessage).where(
            ChatMessage.id == message_id, ChatMessage.organization_id == ctx.organization_id
        )
    ).scalar_one_or_none()
    if message is None or message.deleted_at is not None:
        raise not_found()
    check_channel(db, ctx, message.event_id)
    if kind == "photo":
        document_id, document_kind = message.photo_document_id, DocumentKind.CHAT_PHOTO
    else:
        document_id, document_kind = message.audio_document_id, DocumentKind.CHAT_AUDIO
    if document_id is None:
        raise not_found()
    return file_response(db, get_document(db, ctx.organization_id, document_id, document_kind))
