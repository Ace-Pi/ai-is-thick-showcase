"""Add fixed annotation slots and a campaign footer to visual concepts.

Revision ID: 20260923_0008
Revises: 20260923_0007
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20260923_0008"
down_revision: str | None = "20260923_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("visual_concepts", sa.Column("annotations_json", sa.JSON(), nullable=True))
    op.add_column("visual_concepts", sa.Column("footer", sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column("visual_concepts", "footer")
    op.drop_column("visual_concepts", "annotations_json")
