"""reminder log: qué recordatorio diario ya se mandó a quién (una vez por día)

Revision ID: 0034
Revises: 0033
Create Date: 2026-11-28 21:00:00

Expand: tabla nueva, append-only y con RLS de organización. Bajar la migración solo olvida qué
resúmenes se mandaron (el de hoy podría volver a salir).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from migrations.rls import enable_tenant_rls, grant_append_only

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "reminder_log",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_reminder_log_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_reminder_log_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reminder_log")),
        sa.UniqueConstraint(
            "organization_id", "id", name=op.f("uq_reminder_log_organization_id_id")
        ),
        sa.UniqueConstraint(
            "organization_id",
            "user_id",
            "kind",
            "day",
            name=op.f("uq_reminder_log_organization_id_user_id_kind_day"),
        ),
    )
    grant_append_only("reminder_log")
    enable_tenant_rls("reminder_log")


def downgrade() -> None:
    op.drop_table("reminder_log")
