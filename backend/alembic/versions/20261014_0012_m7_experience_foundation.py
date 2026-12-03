"""Add M7 Experience Foundation tables.

Revision ID: 20261014_0012
Revises: 20261009_0011
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261014_0012"
down_revision: str | None = "20261009_0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table("experiences", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("key", sa.String(160), nullable=False, unique=True), sa.Column("title", sa.String(240), nullable=False), sa.Column("project", sa.String(240)), sa.Column("category", sa.String(120)), sa.Column("summary", sa.Text()), sa.Column("what_i_was_trying_to_do", sa.Text()), sa.Column("what_went_wrong", sa.Text()), sa.Column("what_i_tried", sa.Text()), sa.Column("what_fixed_it", sa.Text()), sa.Column("why_fix_worked", sa.Text()), sa.Column("what_i_learned", sa.Text()), sa.Column("where_used", sa.Text()), sa.Column("status", sa.String(40), nullable=False), sa.Column("evidence_strength", sa.String(40)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_experiences_key", "experiences", ["key"])
    op.create_index("ix_experiences_project", "experiences", ["project"])
    op.create_index("ix_experiences_category", "experiences", ["category"])
    op.create_index("ix_experiences_status", "experiences", ["status"])
    op.create_index("ix_experiences_evidence_strength", "experiences", ["evidence_strength"])
    op.create_table("experience_evidence", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("experience_id", sa.Integer(), sa.ForeignKey("experiences.id", ondelete="CASCADE"), nullable=False), sa.Column("type", sa.String(60), nullable=False), sa.Column("title", sa.String(240), nullable=False), sa.Column("reference", sa.String(1000)), sa.Column("description", sa.Text()), sa.Column("source_url", sa.String(2000)), sa.Column("commit_sha", sa.String(80)), sa.Column("file_path", sa.String(2000)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_experience_evidence_experience_id", "experience_evidence", ["experience_id"])
    op.create_index("ix_experience_evidence_type", "experience_evidence", ["type"])
    op.create_table("experience_lesson_links", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("experience_id", sa.Integer(), sa.ForeignKey("experiences.id", ondelete="CASCADE"), nullable=False), sa.Column("lesson_id", sa.Integer(), sa.ForeignKey("lessons.id", ondelete="RESTRICT"), nullable=False), sa.Column("relationship_type", sa.String(40), nullable=False), sa.UniqueConstraint("experience_id", "lesson_id", name="uq_experience_lesson_link"))
    op.create_index("ix_experience_lesson_links_experience_id", "experience_lesson_links", ["experience_id"])
    op.create_index("ix_experience_lesson_links_lesson_id", "experience_lesson_links", ["lesson_id"])


def downgrade() -> None:
    op.drop_table("experience_lesson_links")
    op.drop_table("experience_evidence")
    op.drop_table("experiences")
