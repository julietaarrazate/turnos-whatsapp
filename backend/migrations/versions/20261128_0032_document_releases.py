"""document releases: archivos liberados del storage (eventos cerrados, ya descargados)

Revision ID: 0032
Revises: 0031
Create Date: 2026-11-28 20:00:00

Expand: tabla nueva, append-only (como documents) y con RLS de organización. Bajar la migración
vuelve a contar los archivos liberados en el espacio usado (los binarios ya no están).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from migrations.rls import enable_tenant_rls, grant_append_only

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "document_releases",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("released_by", sa.Uuid(), nullable=False),
        sa.Column(
            "released_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id", "document_id"],
            ["documents.organization_id", "documents.id"],
            name=op.f("fk_document_releases_organization_id_document_id_documents"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_document_releases_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["released_by"], ["users.id"], name=op.f("fk_document_releases_released_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_releases")),
        sa.UniqueConstraint(
            "organization_id",
            "document_id",
            name=op.f("uq_document_releases_organization_id_document_id"),
        ),
        sa.UniqueConstraint(
            "organization_id", "id", name=op.f("uq_document_releases_organization_id_id")
        ),
    )
    grant_append_only("document_releases")
    enable_tenant_rls("document_releases")


def downgrade() -> None:
    op.drop_table("document_releases")
