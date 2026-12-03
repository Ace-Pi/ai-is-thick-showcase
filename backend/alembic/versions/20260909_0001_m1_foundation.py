"""M1 foundational persistence.

Revision ID: 20260909_0001
Revises:
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20260909_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "app_settings",
        sa.Column("section", sa.String(length=80), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("section"),
    )
    op.create_table(
        "lessons",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=160), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=120), nullable=False),
        sa.Column("project", sa.String(length=240), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("content_potential", sa.String(length=40), nullable=False),
        sa.Column("trying_to_do", sa.Text(), nullable=True),
        sa.Column("what_went_wrong", sa.Text(), nullable=True),
        sa.Column("what_tried", sa.Text(), nullable=True),
        sa.Column("what_fixed_it", sa.Text(), nullable=True),
        sa.Column("why_fix_worked", sa.Text(), nullable=True),
        sa.Column("what_learned", sa.Text(), nullable=True),
        sa.Column("where_used", sa.Text(), nullable=True),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("evidence_strength", sa.String(length=40), nullable=True),
        sa.Column("used_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_lessons_category"), "lessons", ["category"])
    op.create_index(op.f("ix_lessons_key"), "lessons", ["key"], unique=True)
    op.create_index(op.f("ix_lessons_status"), "lessons", ["status"])
    op.create_table(
        "series",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=240), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("season", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", "season", name="uq_series_name_season"),
    )
    op.create_table(
        "series_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("series_id", sa.Integer(), nullable=False),
        sa.Column("lesson_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("working_title", sa.String(length=240), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(["lesson_id"], ["lessons.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["series_id"], ["series.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("series_id", "lesson_id", name="uq_series_item_lesson"),
        sa.UniqueConstraint("series_id", "position", name="uq_series_item_position"),
    )
    op.create_index(op.f("ix_series_items_lesson_id"), "series_items", ["lesson_id"])
    op.create_index(op.f("ix_series_items_series_id"), "series_items", ["series_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_series_items_series_id"), table_name="series_items")
    op.drop_index(op.f("ix_series_items_lesson_id"), table_name="series_items")
    op.drop_table("series_items")
    op.drop_table("series")
    op.drop_index(op.f("ix_lessons_status"), table_name="lessons")
    op.drop_index(op.f("ix_lessons_key"), table_name="lessons")
    op.drop_index(op.f("ix_lessons_category"), table_name="lessons")
    op.drop_table("lessons")
    op.drop_table("app_settings")
