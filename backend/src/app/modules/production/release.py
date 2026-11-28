"""Liberar espacio: borrar del storage las fotos, notas de voz, planos y archivos subidos de un
evento cerrado, después de descargar el .zip. Los comprobantes de gastos y las OC de clientes
no se tocan (son respaldo de la plata).

Los documentos quedan como registro (marcados como liberados); abrir uno responde 410.
"""

from uuid import UUID

from sqlalchemy import func, select

from app.core.db import AppSession
from app.core.errors import AppError
from app.core.permissions import Permission
from app.modules.auth import TenantContext
from app.modules.documents import Document, release, released_ids
from app.modules.events import EventStatus, get_event
from app.modules.production.models import EventFile, PiecePlan, PieceProgress
from app.modules.production.schemas import EventStorageOut
from app.modules.production.service import _audit


def _document_ids(db: AppSession, ctx: TenantContext, event_id: UUID) -> set[UUID]:
    org = ctx.organization_id
    ids: set[UUID] = set()
    for photo, audio in db.execute(
        select(PieceProgress.photo_document_id, PieceProgress.audio_document_id).where(
            PieceProgress.organization_id == org, PieceProgress.event_id == event_id
        )
    ):
        ids.update(i for i in (photo, audio) if i is not None)
    ids.update(
        db.scalars(
            select(PiecePlan.document_id).where(
                PiecePlan.organization_id == org, PiecePlan.event_id == event_id
            )
        )
    )
    ids.update(
        i
        for i in db.scalars(
            select(EventFile.document_id).where(
                EventFile.organization_id == org, EventFile.event_id == event_id
            )
        )
        if i is not None
    )
    return ids


def _size(db: AppSession, ctx: TenantContext, ids: set[UUID]) -> int:
    if not ids:
        return 0
    return int(
        db.scalar(
            select(func.coalesce(func.sum(Document.size), 0)).where(
                Document.organization_id == ctx.organization_id, Document.id.in_(ids)
            )
        )
        or 0
    )


def storage(db: AppSession, ctx: TenantContext, event_id: UUID) -> EventStorageOut:
    event = get_event(db, ctx, event_id)
    ids = _document_ids(db, ctx, event.id)
    gone = released_ids(db, ctx.organization_id, ids)
    kept = ids - gone
    return EventStorageOut(
        files=len(kept),
        bytes=_size(db, ctx, kept),
        released_files=len(gone),
        released_bytes=_size(db, ctx, gone),
        closed=EventStatus(event.status) is EventStatus.CLOSED,
        can_release=ctx.can(Permission.EVENT_CLOSE),
    )


def release_files(
    db: AppSession, ctx: TenantContext, event_id: UUID
) -> tuple[EventStorageOut, list[str]]:
    """Devuelve el estado nuevo y las claves a borrar del storage (después del COMMIT)."""
    event = get_event(db, ctx, event_id)
    if EventStatus(event.status) is not EventStatus.CLOSED:
        raise AppError(409, "event_not_closed", "Se libera espacio solo de eventos cerrados")
    ids = _document_ids(db, ctx, event.id)
    size = _size(db, ctx, ids - released_ids(db, ctx.organization_id, ids))
    keys = release(db, ctx.organization_id, ctx.user_id, ids)
    if keys:
        _audit(db, ctx, "event.files_released", event.id, after={"files": len(keys), "bytes": size})
    return storage(db, ctx, event.id), keys
