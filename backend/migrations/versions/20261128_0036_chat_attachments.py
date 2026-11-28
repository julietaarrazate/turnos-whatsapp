"""chat attachments: foto o nota de voz en un mensaje del chat

Revision ID: 0036
Revises: 0035
Create Date: 2026-11-28 23:30:00

Expand: dos columnas opcionales y CHAT_PHOTO / CHAT_AUDIO en documents.kind. El downgrade falla
si ya hay documentos de esos tipos (no se pierden archivos en silencio).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KINDS_OLD = (
    "kind IN ('RECEIPT', 'PURCHASE_ORDER', 'PROGRESS_PHOTO', 'PIECE_PLAN', 'VOICE_NOTE', "
    "'EVENT_FILE')"
)
_KINDS_NEW = (
    "kind IN ('RECEIPT', 'PURCHASE_ORDER', 'PROGRESS_PHOTO', 'PIECE_PLAN', 'VOICE_NOTE', "
    "'EVENT_FILE', 'CHAT_PHOTO', 'CHAT_AUDIO')"
)


def _kinds(check: str) -> None:
    op.drop_constraint(op.f("ck_documents_kind"), "documents", type_="check")
    op.create_check_constraint(op.f("ck_documents_kind"), "documents", check)


def upgrade() -> None:
    _kinds(_KINDS_NEW)
    op.add_column("chat_messages", sa.Column("photo_document_id", sa.Uuid(), nullable=True))
    op.add_column("chat_messages", sa.Column("audio_document_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_chat_messages_organization_id_audio_document_id_documents"),
        "chat_messages",
        "documents",
        ["organization_id", "audio_document_id"],
        ["organization_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        op.f("fk_chat_messages_organization_id_photo_document_id_documents"),
        "chat_messages",
        "documents",
        ["organization_id", "photo_document_id"],
        ["organization_id", "id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_chat_messages_organization_id_photo_document_id_documents"),
        "chat_messages",
        type_="foreignkey",
    )
    op.drop_constraint(
        op.f("fk_chat_messages_organization_id_audio_document_id_documents"),
        "chat_messages",
        type_="foreignkey",
    )
    op.drop_column("chat_messages", "audio_document_id")
    op.drop_column("chat_messages", "photo_document_id")
    _kinds(_KINDS_OLD)
