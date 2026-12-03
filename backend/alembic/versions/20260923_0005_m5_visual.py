"""M5 visual assets, templates, concepts and poster exports.

Revision ID: 20260923_0005
Revises: 20260909_0004
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20260923_0005"
down_revision: str | None = "20260909_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "assets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=160), nullable=False),
        sa.Column("name", sa.String(length=240), nullable=False),
        sa.Column("type", sa.String(length=40), nullable=False),
        sa.Column("category", sa.String(length=120), nullable=False),
        sa.Column("file_path", sa.String(length=2000), nullable=True),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("approved", sa.Boolean(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key", name="uq_asset_key"),
    )
    op.create_index(op.f("ix_assets_key"), "assets", ["key"])
    op.create_index(op.f("ix_assets_type"), "assets", ["type"])
    op.create_index(op.f("ix_assets_category"), "assets", ["category"])
    op.create_index(op.f("ix_assets_approved"), "assets", ["approved"])

    op.create_table(
        "poster_templates",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=160), nullable=False),
        sa.Column("name", sa.String(length=240), nullable=False),
        sa.Column("layout_type", sa.String(length=80), nullable=False),
        sa.Column("template_config_json", sa.JSON(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key", name="uq_poster_template_key"),
    )
    op.create_index(op.f("ix_poster_templates_key"), "poster_templates", ["key"])
    op.create_index(op.f("ix_poster_templates_layout_type"), "poster_templates", ["layout_type"])
    op.create_index(op.f("ix_poster_templates_active"), "poster_templates", ["active"])

    op.create_table(
        "visual_concepts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("package_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("metaphor", sa.Text(), nullable=False),
        sa.Column("desired_pose_tags", sa.JSON(), nullable=False),
        sa.Column("robot_asset_id", sa.Integer(), nullable=False),
        sa.Column("template_id", sa.Integer(), nullable=False),
        sa.Column("headline", sa.String(length=500), nullable=False),
        sa.Column("subheadline", sa.String(length=1000), nullable=True),
        sa.Column("annotation", sa.String(length=1000), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["package_id"], ["content_packages.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["robot_asset_id"], ["assets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["template_id"], ["poster_templates.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("package_id", "version", name="uq_visual_concept_version"),
    )
    op.create_index(op.f("ix_visual_concepts_package_id"), "visual_concepts", ["package_id"])
    op.create_index(op.f("ix_visual_concepts_robot_asset_id"), "visual_concepts", ["robot_asset_id"])
    op.create_index(op.f("ix_visual_concepts_template_id"), "visual_concepts", ["template_id"])
    op.create_index(op.f("ix_visual_concepts_status"), "visual_concepts", ["status"])

    op.create_table(
        "poster_exports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("package_id", sa.Integer(), nullable=False),
        sa.Column("visual_concept_id", sa.Integer(), nullable=False),
        sa.Column("size", sa.String(length=40), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("file_path", sa.String(length=2000), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["package_id"], ["content_packages.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["visual_concept_id"], ["visual_concepts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("visual_concept_id", "size", name="uq_poster_export_concept_size"),
    )
    op.create_index(op.f("ix_poster_exports_package_id"), "poster_exports", ["package_id"])
    op.create_index(op.f("ix_poster_exports_visual_concept_id"), "poster_exports", ["visual_concept_id"])
    op.create_index(op.f("ix_poster_exports_size"), "poster_exports", ["size"])


def downgrade() -> None:
    op.drop_index(op.f("ix_poster_exports_size"), table_name="poster_exports")
    op.drop_index(op.f("ix_poster_exports_visual_concept_id"), table_name="poster_exports")
    op.drop_index(op.f("ix_poster_exports_package_id"), table_name="poster_exports")
    op.drop_table("poster_exports")
    op.drop_index(op.f("ix_visual_concepts_status"), table_name="visual_concepts")
    op.drop_index(op.f("ix_visual_concepts_template_id"), table_name="visual_concepts")
    op.drop_index(op.f("ix_visual_concepts_robot_asset_id"), table_name="visual_concepts")
    op.drop_index(op.f("ix_visual_concepts_package_id"), table_name="visual_concepts")
    op.drop_table("visual_concepts")
    op.drop_index(op.f("ix_poster_templates_active"), table_name="poster_templates")
    op.drop_index(op.f("ix_poster_templates_layout_type"), table_name="poster_templates")
    op.drop_index(op.f("ix_poster_templates_key"), table_name="poster_templates")
    op.drop_table("poster_templates")
    op.drop_index(op.f("ix_assets_approved"), table_name="assets")
    op.drop_index(op.f("ix_assets_category"), table_name="assets")
    op.drop_index(op.f("ix_assets_type"), table_name="assets")
    op.drop_index(op.f("ix_assets_key"), table_name="assets")
    op.drop_table("assets")
