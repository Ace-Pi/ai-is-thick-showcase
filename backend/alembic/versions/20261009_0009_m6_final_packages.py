"""Add final-package approvals and manual publication records.

Revision ID: 20261009_0009
Revises: 20260923_0008
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20261009_0009"
down_revision: str | None = "20260923_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("content_packages", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("content_packages", sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "publications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("package_id", sa.Integer(), nullable=False),
        sa.Column("platform", sa.String(length=40), nullable=False),
        sa.Column("url", sa.String(length=2000), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["package_id"], ["content_packages.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("package_id", "platform", name="uq_publication_package_platform"),
    )
    op.create_index("ix_publications_package_id", "publications", ["package_id"])
    op.create_index("ix_publications_platform", "publications", ["platform"])
    # Before M6, `ready` meant approved copy only. The M6 meaning is a
    # deliberate final-package action, so legacy rows return to drafting for
    # one explicit review rather than silently bypassing that new gate.
    op.execute("UPDATE content_packages SET status = 'drafting' WHERE status = 'ready'")


def downgrade() -> None:
    op.drop_index("ix_publications_platform", table_name="publications")
    op.drop_index("ix_publications_package_id", table_name="publications")
    op.drop_table("publications")
    op.drop_column("content_packages", "published_at")
    op.drop_column("content_packages", "approved_at")
