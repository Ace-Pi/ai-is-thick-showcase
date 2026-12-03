"""M4 content workflow and immutable output versions.

Revision ID: 20260909_0004
Revises: 20260909_0003
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20260909_0004"
down_revision: str | None = "20260909_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "content_packages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("lesson_id", sa.Integer(), nullable=False),
        sa.Column("series_item_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["lesson_id"], ["lessons.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["series_item_id"], ["series_items.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("series_item_id", name="uq_content_package_series_item"),
    )
    op.create_index(
        op.f("ix_content_packages_lesson_id"), "content_packages", ["lesson_id"]
    )
    op.create_index(
        op.f("ix_content_packages_series_item_id"),
        "content_packages",
        ["series_item_id"],
    )
    op.create_index(
        op.f("ix_content_packages_status"), "content_packages", ["status"]
    )
    op.create_table(
        "content_angle_sets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("package_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("angles", sa.JSON(), nullable=False),
        sa.Column("selected_index", sa.Integer(), nullable=True),
        sa.Column("selected_angle", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["package_id"], ["content_packages.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("package_id", "version", name="uq_content_angle_set_version"),
    )
    op.create_index(
        op.f("ix_content_angle_sets_package_id"),
        "content_angle_sets",
        ["package_id"],
    )
    op.create_index(
        op.f("ix_content_angle_sets_status"), "content_angle_sets", ["status"]
    )
    op.create_table(
        "content_brief_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("package_id", sa.Integer(), nullable=False),
        sa.Column("angle_set_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("content_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["angle_set_id"], ["content_angle_sets.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["package_id"], ["content_packages.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("package_id", "version", name="uq_content_brief_version"),
    )
    op.create_index(
        op.f("ix_content_brief_versions_package_id"),
        "content_brief_versions",
        ["package_id"],
    )
    op.create_index(
        op.f("ix_content_brief_versions_angle_set_id"),
        "content_brief_versions",
        ["angle_set_id"],
    )
    op.create_index(
        op.f("ix_content_brief_versions_status"),
        "content_brief_versions",
        ["status"],
    )
    op.create_table(
        "content_draft_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("package_id", sa.Integer(), nullable=False),
        sa.Column("platform", sa.String(length=40), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("content_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["package_id"], ["content_packages.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "package_id",
            "platform",
            "version",
            name="uq_content_draft_platform_version",
        ),
    )
    op.create_index(
        op.f("ix_content_draft_versions_package_id"),
        "content_draft_versions",
        ["package_id"],
    )
    op.create_index(
        op.f("ix_content_draft_versions_platform"),
        "content_draft_versions",
        ["platform"],
    )
    op.create_index(
        op.f("ix_content_draft_versions_status"),
        "content_draft_versions",
        ["status"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_content_draft_versions_status"), table_name="content_draft_versions")
    op.drop_index(op.f("ix_content_draft_versions_platform"), table_name="content_draft_versions")
    op.drop_index(op.f("ix_content_draft_versions_package_id"), table_name="content_draft_versions")
    op.drop_table("content_draft_versions")
    op.drop_index(op.f("ix_content_brief_versions_status"), table_name="content_brief_versions")
    op.drop_index(op.f("ix_content_brief_versions_angle_set_id"), table_name="content_brief_versions")
    op.drop_index(op.f("ix_content_brief_versions_package_id"), table_name="content_brief_versions")
    op.drop_table("content_brief_versions")
    op.drop_index(op.f("ix_content_angle_sets_status"), table_name="content_angle_sets")
    op.drop_index(op.f("ix_content_angle_sets_package_id"), table_name="content_angle_sets")
    op.drop_table("content_angle_sets")
    op.drop_index(op.f("ix_content_packages_status"), table_name="content_packages")
    op.drop_index(op.f("ix_content_packages_series_item_id"), table_name="content_packages")
    op.drop_index(op.f("ix_content_packages_lesson_id"), table_name="content_packages")
    op.drop_table("content_packages")
