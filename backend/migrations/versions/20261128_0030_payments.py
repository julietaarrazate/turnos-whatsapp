"""payments: pagos a proveedores y cobros al cliente por evento

Revision ID: 0030
Revises: 0029
Create Date: 2026-11-28 18:00:00

Expand: tabla nueva con RLS de organización. Bajar la migración borra los pagos y cobros
cargados (los eventos y proveedores no cambian).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from migrations.rls import enable_tenant_rls, grant_crud

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "payments",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("direction", sa.String(length=3), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=True),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("fx_rate", sa.Numeric(precision=14, scale=6), nullable=False),
        sa.Column("amount_base", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("paid_on", sa.Date(), nullable=True),
        sa.Column("method", sa.String(length=10), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("void_reason", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("currency IN ('ARS', 'USD')", name=op.f("ck_payments_currency")),
        sa.CheckConstraint(
            "direction = 'OUT' OR supplier_id IS NULL", name=op.f("ck_payments_supplier_only_out")
        ),
        sa.CheckConstraint("direction IN ('OUT', 'IN')", name=op.f("ck_payments_direction")),
        sa.CheckConstraint(
            "kind IN ('DEPOSIT', 'BALANCE', 'OTHER')", name=op.f("ck_payments_kind")
        ),
        sa.CheckConstraint(
            "method IS NULL OR method IN ('TRANSFER', 'CASH', 'CHECK', 'CARD', 'OTHER')",
            name=op.f("ck_payments_method"),
        ),
        sa.CheckConstraint("amount > 0", name=op.f("ck_payments_amount_positive")),
        sa.CheckConstraint(
            "due_date IS NOT NULL OR paid_on IS NOT NULL", name=op.f("ck_payments_due_or_paid")
        ),
        sa.CheckConstraint("fx_rate > 0", name=op.f("ck_payments_fx_rate_positive")),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_payments_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "event_id"],
            ["events.organization_id", "events.id"],
            name=op.f("fk_payments_organization_id_event_id_events"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "supplier_id"],
            ["suppliers.organization_id", "suppliers.id"],
            name=op.f("fk_payments_organization_id_supplier_id_suppliers"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_payments_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments")),
        sa.UniqueConstraint("organization_id", "id", name=op.f("uq_payments_organization_id_id")),
    )
    op.create_index(
        "ix_payments_org_due",
        "payments",
        ["organization_id", "direction", "paid_on", "due_date"],
        unique=False,
    )
    op.create_index(
        "ix_payments_org_event", "payments", ["organization_id", "event_id"], unique=False
    )
    grant_crud("payments")
    enable_tenant_rls("payments")


def downgrade() -> None:
    op.drop_index("ix_payments_org_event", table_name="payments")
    op.drop_index("ix_payments_org_due", table_name="payments")
    op.drop_table("payments")
