"""Store the explicitly selected visual for a final package.

Revision ID: 20261009_0010
Revises: 20261009_0009
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20261009_0010"
down_revision: str | None = "20261009_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "content_packages",
        sa.Column("selected_visual_concept_id", sa.Integer(), nullable=True),
    )
    op.create_index(
        "ix_content_packages_selected_visual_concept_id",
        "content_packages",
        ["selected_visual_concept_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_content_packages_selected_visual_concept_id", table_name="content_packages")
    op.drop_column("content_packages", "selected_visual_concept_id")
