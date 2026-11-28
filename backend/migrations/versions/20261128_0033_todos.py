"""todos: pendientes sueltos (con o sin evento, con prioridad y responsable)

Revision ID: 0033
Revises: 0032
Create Date: 2026-11-28 20:33:45

Expand: tabla nueva con RLS de organización. Bajar la migración borra los pendientes anotados.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from migrations.rls import enable_tenant_rls, grant_crud

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "todos",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("priority", sa.String(length=10), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("event_id", sa.Uuid(), nullable=True),
        sa.Column("assignee_user_id", sa.Uuid(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("done_by", sa.Uuid(), nullable=True),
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
        sa.CheckConstraint(
            "priority IN ('URGENT', 'HIGH', 'NORMAL')", name=op.f("ck_todos_priority")
        ),
        sa.ForeignKeyConstraint(
            ["assignee_user_id"], ["users.id"], name=op.f("fk_todos_assignee_user_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_todos_created_by_users")
        ),
        sa.ForeignKeyConstraint(["done_by"], ["users.id"], name=op.f("fk_todos_done_by_users")),
        sa.ForeignKeyConstraint(
            ["organization_id", "event_id"],
            ["events.organization_id", "events.id"],
            name=op.f("fk_todos_organization_id_event_id_events"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_todos_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_todos")),
        sa.UniqueConstraint("organization_id", "id", name=op.f("uq_todos_organization_id_id")),
    )
    op.create_index(
        "ix_todos_open_by_assignee",
        "todos",
        ["organization_id", "assignee_user_id", "done_at"],
        unique=False,
    )
    grant_crud("todos")
    enable_tenant_rls("todos")


def downgrade() -> None:
    op.drop_index("ix_todos_open_by_assignee", table_name="todos")
    op.drop_table("todos")
