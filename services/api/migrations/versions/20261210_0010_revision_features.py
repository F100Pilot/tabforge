"""revision features

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-10

What a transcription was made from, before quantization (ADR-0020): the cleaned notes in seconds
and the beat times, so the rhythm can be learnt by quantizing again without the models.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "revision_features",
        sa.Column("revision_id", sa.UUID(), nullable=False),
        sa.Column("features", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["revision_id"],
            ["tab_revisions.id"],
            name=op.f("fk_revision_features_revision_id_tab_revisions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("revision_id", name=op.f("pk_revision_features")),
    )


def downgrade() -> None:
    op.drop_table("revision_features")
