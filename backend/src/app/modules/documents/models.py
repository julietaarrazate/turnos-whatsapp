from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, tenant_fk, tenant_unique
from app.core.enums import check_in


class DocumentKind(StrEnum):
    RECEIPT = "RECEIPT"  # comprobante de un gasto (O-04)
    PURCHASE_ORDER = "PURCHASE_ORDER"  # OC de una aprobación manual (P-06)
    PROGRESS_PHOTO = "PROGRESS_PHOTO"  # foto de avance de una pieza (taller, montaje)
    PIECE_PLAN = "PIECE_PLAN"  # plano o diseño de una pieza (PDF o imagen), con versiones
    VOICE_NOTE = "VOICE_NOTE"  # nota de voz de un avance (≤ 1 minuto)
    EVENT_FILE = "EVENT_FILE"  # archivo del evento: brief, manual de marca, render, permiso…
    CHAT_PHOTO = "CHAT_PHOTO"  # foto mandada en el chat interno
    CHAT_AUDIO = "CHAT_AUDIO"  # nota de voz mandada en el chat interno (≤ 1 minuto)


class Document(IdMixin, Base):
    """Un archivo subido (DOMAIN_MODEL §2.8). Inmutable: el runtime solo puede leer e insertar.

    La entidad dueña lo referencia con una FK compuesta (``expenses.receipt_document_id``,
    ``proposals.po_document_id``) y es la que decide quién puede descargarlo.
    """

    __tablename__ = "documents"
    __table_args__ = (
        tenant_unique(),
        CheckConstraint(check_in("kind", DocumentKind), name="kind"),
        CheckConstraint("size > 0", name="size_positive"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT")
    )
    kind: Mapped[str] = mapped_column(String(16))
    storage_key: Mapped[str] = mapped_column(String(200))  # sin datos del usuario
    filename: Mapped[str] = mapped_column(String(200))  # el nombre original, para descargar
    mime: Mapped[str] = mapped_column(String(100))  # detectado por contenido, no declarado
    size: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class DocumentRelease(IdMixin, Base):
    """El archivo se borró del storage para liberar espacio (eventos cerrados, después de
    descargar el .zip). El documento queda como registro; solo crece: no se edita ni se borra."""

    __tablename__ = "document_releases"
    __table_args__ = (
        tenant_unique(),
        tenant_fk("document_id", "documents"),
        UniqueConstraint("organization_id", "document_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT")
    )
    document_id: Mapped[UUID]
    released_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    released_at: Mapped[datetime] = mapped_column(server_default=func.now())
