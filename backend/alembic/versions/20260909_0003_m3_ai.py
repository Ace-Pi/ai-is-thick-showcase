"""M3 AI profiles and call logging.

Revision ID: 20260909_0003
Revises: 20260909_0002
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20260909_0003"
down_revision: str | None = "20260909_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_profiles",
        sa.Column("task_type", sa.String(length=80), nullable=False),
        sa.Column("provider", sa.String(length=80), nullable=False),
        sa.Column("model", sa.String(length=240), nullable=False),
        sa.Column("temperature", sa.Float(), nullable=False),
        sa.Column("token_limit", sa.Integer(), nullable=False),
        sa.Column("timeout_seconds", sa.Float(), nullable=False),
        sa.Column("max_retries", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("task_type"),
    )
    op.create_index(op.f("ix_ai_profiles_provider"), "ai_profiles", ["provider"])
    op.create_table(
        "ai_call_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("task_type", sa.String(length=80), nullable=False),
        sa.Column("provider", sa.String(length=80), nullable=False),
        sa.Column("model", sa.String(length=240), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ai_call_logs_provider"), "ai_call_logs", ["provider"])
    op.create_index(op.f("ix_ai_call_logs_success"), "ai_call_logs", ["success"])
    op.create_index(op.f("ix_ai_call_logs_task_type"), "ai_call_logs", ["task_type"])


def downgrade() -> None:
    op.drop_index(op.f("ix_ai_call_logs_task_type"), table_name="ai_call_logs")
    op.drop_index(op.f("ix_ai_call_logs_success"), table_name="ai_call_logs")
    op.drop_index(op.f("ix_ai_call_logs_provider"), table_name="ai_call_logs")
    op.drop_table("ai_call_logs")
    op.drop_index(op.f("ix_ai_profiles_provider"), table_name="ai_profiles")
    op.drop_table("ai_profiles")
