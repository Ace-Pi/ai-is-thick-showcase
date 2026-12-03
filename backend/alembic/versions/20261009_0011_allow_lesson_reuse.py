"""Allow a lesson to support more than one episode in the same series.

Revision ID: 20261009_0011
Revises: 20261009_0010
"""
from collections.abc import Sequence

from alembic import op


revision: str = "20261009_0011"
down_revision: str | None = "20261009_0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # SQLite rebuilds this table through batch mode, preserving episode rows.
    with op.batch_alter_table("series_items") as batch_op:
        batch_op.drop_constraint("uq_series_item_lesson", type_="unique")


def downgrade() -> None:
    with op.batch_alter_table("series_items") as batch_op:
        batch_op.create_unique_constraint(
            "uq_series_item_lesson", ["series_id", "lesson_id"]
        )
