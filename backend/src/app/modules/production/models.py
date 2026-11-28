from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin, tenant_fk, tenant_unique
from app.core.enums import check_in


class HireStatus(StrEnum):
    """Lista de contratación, como la sigue la piloto en su planilla: cotizado → confirmado →
    factura cargada → pagado (siempre hacia adelante) · cancelado antes de facturar."""

    TO_HIRE = "TO_HIRE"  # cotizado / a contratar
    CONFIRMED = "CONFIRMED"
    INVOICED = "INVOICED"  # factura cargada
    PAID = "PAID"
    CANCELLED = "CANCELLED"


class TaskStatus(StrEnum):
    TODO = "TODO"
    IN_PROGRESS = "IN_PROGRESS"
    DONE = "DONE"


def _org_fk() -> Mapped[UUID]:
    return mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"))


class EventSupplier(IdMixin, TimestampMixin, Base):
    """La lista de contratación: un renglón por proveedor de la versión aceptada."""

    __tablename__ = "event_suppliers"
    __table_args__ = (
        tenant_unique(),
        tenant_fk("event_id", "events", ondelete="CASCADE"),
        tenant_fk("supplier_id", "suppliers"),
        CheckConstraint(check_in("status", HireStatus), name="status"),
    )

    organization_id: Mapped[UUID] = _org_fk()
    event_id: Mapped[UUID] = mapped_column(index=True)
    supplier_id: Mapped[UUID | None]  # None: ítems sin proveedor (propios o libres)
    supplier_name: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(10), default=HireStatus.TO_HIRE.value)
    # Guardado al iniciar producción: la suma de costos de sus líneas en la baseline.
    budgeted_cost: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    # Snapshot de las líneas (la baseline está congelada, así que no cambia).
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    notes: Mapped[str | None] = mapped_column(Text)
    invoice_number: Mapped[str | None] = mapped_column(String(50))  # Nº de factura del proveedor
    payment_terms: Mapped[str | None] = mapped_column(String(200))  # condición de pago
    confirmed_at: Mapped[datetime | None]
    paid_at: Mapped[datetime | None]
    sort: Mapped[int] = mapped_column(default=0)


class ProductionTask(IdMixin, TimestampMixin, Base):
    __tablename__ = "production_tasks"
    __table_args__ = (
        tenant_unique(),
        tenant_fk("event_id", "events", ondelete="CASCADE"),
        tenant_fk("category_id", "categories"),
        CheckConstraint(check_in("status", TaskStatus), name="status"),
    )

    organization_id: Mapped[UUID] = _org_fk()
    event_id: Mapped[UUID] = mapped_column(index=True)
    title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(12), default=TaskStatus.TODO.value)
    assignee_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    due_date: Mapped[date | None]
    category_id: Mapped[UUID | None]
    line_key: Mapped[UUID | None]
    sort: Mapped[int] = mapped_column(default=0)


class PieceArea(StrEnum):
    """Área de fabricación de una pieza (filtro del tablero)."""

    CARPENTRY = "CARPENTRY"  # carpintería
    METAL = "METAL"  # herrería
    GRAPHICS = "GRAPHICS"  # gráfica, corpóreos, pantallas
    OTHER = "OTHER"


class FileCategory(StrEnum):
    """Cómo se ordenan los archivos del evento (la pestaña Archivos)."""

    CLIENT = "CLIENT"  # del cliente: brief, manual de marca, logos, referencias
    DESIGN = "DESIGN"  # renders, diseños (los planos con versión van en piece_plans)
    ADMIN = "ADMIN"  # OC, permisos del predio, seguros, ART
    OTHER = "OTHER"


class PieceStatus(StrEnum):
    """Fases de una pieza a medida. Se puede ir y volver (un plano rechazado vuelve a diseño)."""

    DESIGN = "DESIGN"  # pendiente diseño
    TO_BUY = "TO_BUY"  # aprobado / a comprar
    IN_WORKSHOP = "IN_WORKSHOP"
    READY = "READY"  # listo para carga
    MOUNTED = "MOUNTED"  # en predio / montado


class EventPiece(IdMixin, TimestampMixin, Base):
    """Una pieza que se fabrica para el evento (mostrador, corpóreo, tarima…)."""

    __tablename__ = "event_pieces"
    __table_args__ = (
        tenant_unique(),
        tenant_fk("event_id", "events", ondelete="CASCADE"),
        CheckConstraint(check_in("area", PieceArea), name="area"),
        CheckConstraint(check_in("status", PieceStatus), name="status"),
    )

    organization_id: Mapped[UUID] = _org_fk()
    event_id: Mapped[UUID] = mapped_column(index=True)
    name: Mapped[str] = mapped_column(String(200))
    area: Mapped[str] = mapped_column(String(10), default=PieceArea.OTHER.value)
    status: Mapped[str] = mapped_column(String(12), default=PieceStatus.DESIGN.value)
    assignee_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    due_date: Mapped[date | None]
    notes: Mapped[str | None] = mapped_column(Text)
    status_changed_at: Mapped[datetime | None]
    sort: Mapped[int] = mapped_column(default=0)


class PieceProgress(IdMixin, Base):
    """Un avance de una pieza: foto y/o nota de quien la está haciendo. Inmutable (como una
    bitácora): no se edita; si algo estuvo mal se sube otro avance."""

    __tablename__ = "piece_updates"
    __table_args__ = (
        tenant_unique(),
        tenant_fk("piece_id", "event_pieces", ondelete="CASCADE"),
        tenant_fk("event_id", "events", ondelete="CASCADE"),
        tenant_fk("photo_document_id", "documents"),
        tenant_fk("audio_document_id", "documents"),
        CheckConstraint(
            "note IS NOT NULL OR photo_document_id IS NOT NULL OR audio_document_id IS NOT NULL",
            name="has_content",
        ),
        Index("ix_piece_updates_piece_created", "piece_id", "created_at"),
        Index("ix_piece_updates_event_created", "event_id", "created_at"),
    )

    organization_id: Mapped[UUID] = _org_fk()
    event_id: Mapped[UUID]
    piece_id: Mapped[UUID]
    author_user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str | None] = mapped_column(Text)
    photo_document_id: Mapped[UUID | None]
    audio_document_id: Mapped[UUID | None]  # nota de voz (≤ 1 minuto)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PiecePlan(IdMixin, Base):
    """Un plano de la pieza (corte y medidas, render, archivo para CNC…). Subir otro con el mismo
    título es una versión nueva: la vigente es la de número más alto. No se edita ni se borra:
    así siempre se sabe con qué plano se fabricó."""

    __tablename__ = "piece_plans"
    __table_args__ = (
        tenant_unique(),
        tenant_fk("piece_id", "event_pieces", ondelete="CASCADE"),
        tenant_fk("event_id", "events", ondelete="CASCADE"),
        tenant_fk("document_id", "documents"),
        UniqueConstraint("piece_id", "title", "version"),
        CheckConstraint("version >= 1", name="version_positive"),
    )

    organization_id: Mapped[UUID] = _org_fk()
    event_id: Mapped[UUID]
    piece_id: Mapped[UUID] = mapped_column(index=True)
    title: Mapped[str] = mapped_column(String(120))
    version: Mapped[int]
    document_id: Mapped[UUID]
    uploaded_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ActivityRead(IdMixin, Base):
    """Hasta cuándo vio cada persona la Actividad: lo posterior (de otros) es la campanita."""

    __tablename__ = "activity_reads"
    __table_args__ = (
        tenant_unique(),
        UniqueConstraint("organization_id", "user_id"),
    )

    organization_id: Mapped[UUID] = _org_fk()
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    seen_at: Mapped[datetime]


class EventFile(IdMixin, Base):
    """Un archivo del evento (subido) o un link (Drive, Dropbox…), ordenado por categoría y,
    si corresponde, atado a una pieza. Exactamente uno de los dos: archivo o link."""

    __tablename__ = "event_files"
    __table_args__ = (
        tenant_unique(),
        tenant_fk("event_id", "events", ondelete="CASCADE"),
        # Al borrar una pieza, sus archivos pasan al evento (pieces.delete_piece los suelta):
        # SET NULL de una FK compuesta también vaciaría organization_id.
        tenant_fk("piece_id", "event_pieces"),
        tenant_fk("document_id", "documents"),
        CheckConstraint(check_in("category", FileCategory), name="category"),
        CheckConstraint("(document_id IS NULL) <> (url IS NULL)", name="file_or_link"),
        CheckConstraint("url IS NULL OR url LIKE 'https://%'", name="https_only"),
        Index("ix_event_files_event_created", "event_id", "created_at"),
    )

    organization_id: Mapped[UUID] = _org_fk()
    event_id: Mapped[UUID]
    piece_id: Mapped[UUID | None]
    category: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(String(200))
    document_id: Mapped[UUID | None]
    url: Mapped[str | None] = mapped_column(String(1000))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ExpectedFile(IdMixin, Base):
    """Un archivo que el evento tiene que tener ("Planimetría del predio"). Está si hay un archivo,
    link o plano del evento con ese nombre; si no, la pestaña Archivos avisa "Falta"."""

    __tablename__ = "event_expected_files"
    __table_args__ = (
        tenant_unique(),
        tenant_fk("event_id", "events", ondelete="CASCADE"),
        CheckConstraint(check_in("category", FileCategory), name="category"),
        UniqueConstraint("event_id", "title"),
    )

    organization_id: Mapped[UUID] = _org_fk()
    event_id: Mapped[UUID] = mapped_column(index=True)
    title: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(10))
    sort: Mapped[int] = mapped_column(default=0)


class ApprovalStatus(StrEnum):
    PENDING = "PENDING"  # el link está mandado, el cliente todavía no respondió
    APPROVED = "APPROVED"
    CHANGES = "CHANGES"  # pidió cambios (con comentario)
    REPLACED = "REPLACED"  # se pidió de nuevo: este link ya no sirve


class FileApproval(IdMixin, Base):
    """Pedido de aprobación de un diseño al cliente por link (sin cuenta). Queda quién respondió,
    cuándo, desde dónde y qué dijo: el "¿cuál era el aprobado?" se contesta mirando acá.
    La decisión no se edita: para otra vuelta se pide de nuevo (otro link)."""

    __tablename__ = "file_approvals"
    __table_args__ = (
        tenant_unique(),
        tenant_fk("event_id", "events", ondelete="CASCADE"),
        tenant_fk("file_id", "event_files", ondelete="CASCADE"),
        CheckConstraint(check_in("status", ApprovalStatus), name="status"),
        Index("ix_file_approvals_file_created", "file_id", "created_at"),
    )

    organization_id: Mapped[UUID] = _org_fk()
    event_id: Mapped[UUID]
    file_id: Mapped[UUID]
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(10), default=ApprovalStatus.PENDING.value)
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime]
    decided_at: Mapped[datetime | None]
    decided_by_name: Mapped[str | None] = mapped_column(String(120))
    comment: Mapped[str | None] = mapped_column(String(1000))
    decision_ip: Mapped[str | None] = mapped_column(String(64))
    decision_user_agent: Mapped[str | None] = mapped_column(String(400))


class VenueSheet(IdMixin, Base):
    """Ficha de un lugar (predio, salón, hotel): accesos, horario de carga, medidas, reglas y
    contactos. Va atada al nombre del lugar del evento, así el próximo evento en el mismo predio
    ya la tiene completa y nadie vuelve a pedir todo por WhatsApp."""

    __tablename__ = "venue_sheets"
    __table_args__ = (
        tenant_unique(),
        UniqueConstraint("organization_id", "name_key"),
        CheckConstraint("maps_url IS NULL OR maps_url LIKE 'https://%'", name="https_only"),
    )

    organization_id: Mapped[UUID] = _org_fk()
    name: Mapped[str] = mapped_column(String(200))
    name_key: Mapped[str] = mapped_column(String(200))  # sin acentos ni mayúsculas
    address: Mapped[str | None] = mapped_column(String(300))
    maps_url: Mapped[str | None] = mapped_column(String(1000))
    load_in: Mapped[str | None] = mapped_column(Text)  # horario de carga, accesos, estacionamiento
    measures: Mapped[str | None] = mapped_column(Text)  # puertas, montacargas, altura, superficie
    rules: Mapped[str | None] = mapped_column(Text)  # reglamento: seguros, ART, horarios, prohibido
    contacts: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PurchaseOrder(IdMixin, Base):
    """Orden de compra a un proveedor, armada desde la lista de contratación.

    Es una foto: una vez emitida no se cambia (si hay que corregirla se anula y se emite otra).
    """

    __tablename__ = "purchase_orders"
    __table_args__ = (
        tenant_unique(),
        tenant_fk("event_id", "events"),
        tenant_fk("event_supplier_id", "event_suppliers"),
        UniqueConstraint("organization_id", "number"),
        CheckConstraint("total >= 0", name="total_positive"),
    )

    organization_id: Mapped[UUID] = _org_fk()
    event_id: Mapped[UUID] = mapped_column(index=True)
    event_supplier_id: Mapped[UUID]
    number: Mapped[int]
    supplier_name: Mapped[str] = mapped_column(String(200))
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    total: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    delivery_date: Mapped[date | None]
    delivery_place: Mapped[str | None] = mapped_column(String(300))
    payment_terms: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    cancelled_at: Mapped[datetime | None]
    cancel_reason: Mapped[str | None] = mapped_column(Text)
