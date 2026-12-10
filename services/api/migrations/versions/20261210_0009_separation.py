"""separation

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-10

Which Demucs stems a band recording was transcribed from (ADR-0019): `guitar` or
`guitar_other_piano`; NULL for guitar-only recordings and for jobs made before.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHECK = "separation IS NULL OR separation IN ('guitar', 'guitar_other_piano')"


def upgrade() -> None:
    for table in ("jobs", "tab_revisions"):
        op.add_column(table, sa.Column("separation", sa.Text(), nullable=True))
        op.create_check_constraint(op.f(f"ck_{table}_separation"), table, CHECK)


def downgrade() -> None:
    for table in ("jobs", "tab_revisions"):
        op.drop_constraint(op.f(f"ck_{table}_separation"), table, type_="check")
        op.drop_column(table, "separation")
