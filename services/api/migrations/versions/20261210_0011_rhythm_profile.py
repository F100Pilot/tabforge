"""rhythm profile

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-10

The quantizer settings learnt per user (ADR-0021), next to the fretting weights.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "fretting_profiles",
        sa.Column("rhythm", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("fretting_profiles", sa.Column("rhythm_status", sa.Text(), nullable=True))
    op.add_column(
        "fretting_profiles", sa.Column("rhythm_default_accuracy", sa.Float(), nullable=True)
    )
    op.add_column(
        "fretting_profiles", sa.Column("rhythm_tuned_accuracy", sa.Float(), nullable=True)
    )
    op.add_column(
        "fretting_profiles",
        sa.Column("rhythm_songs", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_fretting_profiles_rhythm_status"),
        "fretting_profiles",
        "rhythm_status IS NULL OR rhythm_status IN ('ready', 'insufficient')",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_fretting_profiles_rhythm_status"), "fretting_profiles", type_="check"
    )
    for column in (
        "rhythm_songs",
        "rhythm_tuned_accuracy",
        "rhythm_default_accuracy",
        "rhythm_status",
        "rhythm",
    ):
        op.drop_column("fretting_profiles", column)
