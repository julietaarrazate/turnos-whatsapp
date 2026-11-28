"""chat: mensajes del chat interno (por evento y general) y hasta dónde leyó cada persona

Revision ID: 0035
Revises: 0034
Create Date: 2026-11-28 22:30:00

Expand: dos tablas nuevas con FK compuestas a eventos y RLS de organización. Bajar la migración
borra los mensajes.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from migrations.rls import enable_tenant_rls, grant_crud
from sqlalchemy.dialects import postgresql

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "chat_messages",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=True),
        sa.Column("author_user_id", sa.Uuid(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("mentions", postgresql.ARRAY(sa.Uuid()), server_default="{}", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["author_user_id"], ["users.id"], name=op.f("fk_chat_messages_author_user_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "event_id"],
            ["events.organization_id", "events.id"],
            name=op.f("fk_chat_messages_organization_id_event_id_events"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_chat_messages_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_messages")),
        sa.UniqueConstraint(
            "organization_id", "id", name=op.f("uq_chat_messages_organization_id_id")
        ),
    )
    op.create_index(
        "ix_chat_messages_channel",
        "chat_messages",
        ["organization_id", "event_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "chat_reads",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=True),
        sa.Column("last_read_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "event_id"],
            ["events.organization_id", "events.id"],
            name=op.f("fk_chat_reads_organization_id_event_id_events"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_chat_reads_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_chat_reads_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_reads")),
        sa.UniqueConstraint("organization_id", "id", name=op.f("uq_chat_reads_organization_id_id")),
        sa.UniqueConstraint(
            "organization_id",
            "user_id",
            "event_id",
            name=op.f("uq_chat_reads_organization_id_user_id_event_id"),
            postgresql_nulls_not_distinct=True,
        ),
    )
    for table in ("chat_messages", "chat_reads"):
        grant_crud(table)
        enable_tenant_rls(table)


def downgrade() -> None:
    op.drop_table("chat_reads")
    op.drop_index("ix_chat_messages_channel", table_name="chat_messages")
    op.drop_table("chat_messages")
