"""jobs y rate limits: cola de tareas (mails, avisos) y límite de intentos, en la base

Revision ID: 0037
Revises: 0036
Create Date: 2026-11-29 00:00:00

Expand: dos tablas nuevas, de la plataforma (no son de una organización, como push_keys): el
servidor las usa para todas. Bajar la migración vuelve a lo anterior: lo que estuviera en la
cola sin mandar se pierde.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "jobs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("kind", sa.String(length=50), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "run_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("attempts", sa.SmallInteger(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_jobs")),
    )
    op.create_index(
        "ix_jobs_due",
        "jobs",
        ["run_at"],
        unique=False,
        postgresql_where="done_at IS NULL AND failed_at IS NULL",
    )
    op.create_table(
        "rate_limit_hits",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("key", sa.String(length=300), nullable=False),
        sa.Column(
            "at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rate_limit_hits")),
    )
    op.create_index("ix_rate_limit_hits_key_at", "rate_limit_hits", ["key", "at"], unique=False)
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON jobs TO app_runtime")
    op.execute("GRANT USAGE ON SEQUENCE jobs_id_seq TO app_runtime")
    op.execute("GRANT SELECT, INSERT, DELETE ON rate_limit_hits TO app_runtime")
    op.execute("GRANT USAGE ON SEQUENCE rate_limit_hits_id_seq TO app_runtime")


def downgrade() -> None:
    op.drop_index("ix_rate_limit_hits_key_at", table_name="rate_limit_hits")
    op.drop_table("rate_limit_hits")
    op.drop_index(
        "ix_jobs_due", table_name="jobs", postgresql_where="done_at IS NULL AND failed_at IS NULL"
    )
    op.drop_table("jobs")
