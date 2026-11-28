from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin, tenant_fk, tenant_unique
from app.core.enums import check_in


class ExpenseCurrency(StrEnum):
    ARS = "ARS"
    USD = "USD"


def _org_fk() -> Mapped[UUID]:
    return mapped_column(ForeignKey("organizations.id", ondelete="RESTRICT"))


class Expense(IdMixin, TimestampMixin, Base):
    """Un costo real del evento (DOMAIN_MODEL §2.8, D-21).

    Siempre tiene evento. Se compara con lo presupuestado por línea (``line_key`` de la versión
    aceptada) o, si no está vinculado, por categoría ("No presupuestado"): por eso pide al menos
    una de las dos. El monto efectivo se normaliza como en el motor (L1–L2): un RI computa el
    costo sin IVA; los demás, con IVA; y todo en pesos.
    """

    __tablename__ = "expenses"
    __table_args__ = (
        tenant_unique(),
        tenant_fk("event_id", "events", ondelete="CASCADE"),
        tenant_fk("supplier_id", "suppliers"),
        tenant_fk("category_id", "categories"),
        tenant_fk("receipt_document_id", "documents"),
        Index("uq_expenses_receipt", "receipt_document_id", unique=True),
        CheckConstraint(check_in("currency", ExpenseCurrency), name="currency"),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("iva_rate >= 0 AND iva_rate < 1", name="iva_rate"),
        CheckConstraint("fx_rate > 0", name="fx_rate_positive"),
        CheckConstraint("line_key IS NOT NULL OR category_id IS NOT NULL", name="line_or_category"),
    )

    organization_id: Mapped[UUID] = _org_fk()
    event_id: Mapped[UUID] = mapped_column(index=True)
    supplier_id: Mapped[UUID | None]
    category_id: Mapped[UUID | None]
    line_key: Mapped[UUID | None]  # línea de la versión aceptada (opcional)
    description: Mapped[str] = mapped_column(String(200))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))  # tal como dice el comprobante
    currency: Mapped[str] = mapped_column(String(3), default=ExpenseCurrency.ARS.value)
    amount_includes_iva: Mapped[bool] = mapped_column(Boolean, default=True)
    iva_rate: Mapped[Decimal] = mapped_column(Numeric(5, 4), default=Decimal("0.21"))
    fx_rate: Mapped[Decimal] = mapped_column(Numeric(14, 6), default=Decimal(1))
    amount_base: Mapped[Decimal] = mapped_column(Numeric(18, 2))  # efectivo, en pesos
    expense_date: Mapped[date]
    receipt_document_id: Mapped[UUID | None]  # foto o PDF del comprobante
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))


class PaymentDirection(StrEnum):
    OUT = "OUT"  # pago a un proveedor
    IN = "IN"  # cobro al cliente


class PaymentKind(StrEnum):
    DEPOSIT = "DEPOSIT"  # seña / anticipo
    BALANCE = "BALANCE"  # saldo
    OTHER = "OTHER"


class PaymentMethod(StrEnum):
    TRANSFER = "TRANSFER"
    CASH = "CASH"
    CHECK = "CHECK"
    CARD = "CARD"
    OTHER = "OTHER"


class Payment(IdMixin, TimestampMixin, Base):
    """Un pago a un proveedor o un cobro al cliente del evento: programado (con vencimiento) o
    ya hecho (``paid_on``). Una vez hecho, el importe no se cambia: se anula y se carga de nuevo
    (queda el registro de la anulación)."""

    __tablename__ = "payments"
    __table_args__ = (
        tenant_unique(),
        tenant_fk("event_id", "events"),
        tenant_fk("supplier_id", "suppliers"),
        Index("ix_payments_org_event", "organization_id", "event_id"),
        Index("ix_payments_org_due", "organization_id", "direction", "paid_on", "due_date"),
        CheckConstraint(check_in("direction", PaymentDirection), name="direction"),
        CheckConstraint(check_in("kind", PaymentKind), name="kind"),
        CheckConstraint(f"method IS NULL OR {check_in('method', PaymentMethod)}", name="method"),
        CheckConstraint(check_in("currency", ExpenseCurrency), name="currency"),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("fx_rate > 0", name="fx_rate_positive"),
        CheckConstraint("direction = 'OUT' OR supplier_id IS NULL", name="supplier_only_out"),
        CheckConstraint("due_date IS NOT NULL OR paid_on IS NOT NULL", name="due_or_paid"),
    )

    organization_id: Mapped[UUID] = _org_fk()
    event_id: Mapped[UUID]
    direction: Mapped[str] = mapped_column(String(3))
    supplier_id: Mapped[UUID | None]
    kind: Mapped[str] = mapped_column(String(10), default=PaymentKind.OTHER.value)
    description: Mapped[str | None] = mapped_column(String(200))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3), default=ExpenseCurrency.ARS.value)
    fx_rate: Mapped[Decimal] = mapped_column(Numeric(14, 6), default=Decimal(1))
    amount_base: Mapped[Decimal] = mapped_column(Numeric(18, 2))  # en pesos
    due_date: Mapped[date | None]  # vencimiento (programado)
    paid_on: Mapped[date | None]  # cuándo se pagó / cobró
    method: Mapped[str | None] = mapped_column(String(10))
    voided_at: Mapped[datetime | None]
    void_reason: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
