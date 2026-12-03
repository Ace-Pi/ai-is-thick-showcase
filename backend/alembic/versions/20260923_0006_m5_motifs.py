"""M5 deterministic visual motifs.

Revision ID: 20260923_0006
Revises: 20260923_0005
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20260923_0006"
down_revision: str | None = "20260923_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("visual_concepts", sa.Column("motif_prompt", sa.Text(), nullable=True))
    op.add_column("visual_concepts", sa.Column("motif_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("visual_concepts", "motif_json")
    op.drop_column("visual_concepts", "motif_prompt")
