"""M7.3 ordered carousel versions and slides."""
from alembic import op
import sqlalchemy as sa
revision = "20261014_0014"
down_revision = "20261014_0013"
branch_labels = depends_on = None

def upgrade():
    op.create_table("experience_carousels", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("package_id", sa.Integer(), sa.ForeignKey("experience_packages.id", ondelete="CASCADE"), nullable=False), sa.Column("version", sa.Integer(), nullable=False), sa.Column("carousel_type", sa.String(40), nullable=False), sa.Column("title", sa.String(240), nullable=False), sa.Column("status", sa.String(40), nullable=False), sa.Column("source_snapshot_json", sa.JSON(), nullable=False), sa.Column("outline_approved_at", sa.DateTime(timezone=True)), sa.Column("approved_at", sa.DateTime(timezone=True)), sa.Column("export_dir", sa.String()), sa.Column("export_caption_id", sa.Integer()), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("package_id", "version", name="uq_experience_carousel_version"))
    op.create_index("ix_experience_carousels_package_id", "experience_carousels", ["package_id"])
    op.create_table("experience_carousel_slides", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("carousel_id", sa.Integer(), sa.ForeignKey("experience_carousels.id", ondelete="CASCADE"), nullable=False), sa.Column("position", sa.Integer(), nullable=False), sa.Column("content_json", sa.JSON(), nullable=False), sa.Column("approved_at", sa.DateTime(timezone=True)), sa.UniqueConstraint("carousel_id", "position", name="uq_experience_carousel_slide_position"))
    op.create_index("ix_experience_carousel_slides_carousel_id", "experience_carousel_slides", ["carousel_id"])

def downgrade():
    op.drop_table("experience_carousel_slides")
    op.drop_table("experience_carousels")
