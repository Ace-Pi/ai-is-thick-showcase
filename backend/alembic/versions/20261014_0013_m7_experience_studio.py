"""Experience story review, packages, captions and poster versions."""
from alembic import op
import sqlalchemy as sa

revision = "20261014_0013"
down_revision = "20261014_0012"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("experience_story_reviews", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("experience_id", sa.Integer(), sa.ForeignKey("experiences.id", ondelete="CASCADE"), nullable=False), sa.Column("questions_json", sa.JSON(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_experience_story_reviews_experience_id", "experience_story_reviews", ["experience_id"])
    op.create_table("experience_packages", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("experience_id", sa.Integer(), sa.ForeignKey("experiences.id", ondelete="RESTRICT"), nullable=False), sa.Column("format", sa.String(40), nullable=False), sa.Column("status", sa.String(40), nullable=False), sa.Column("outline", sa.String()), sa.Column("current_caption_version_id", sa.Integer()), sa.Column("current_visual_version_id", sa.Integer()), sa.Column("approved_at", sa.DateTime(timezone=True)), sa.Column("published_at", sa.DateTime(timezone=True)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_experience_packages_experience_id", "experience_packages", ["experience_id"])
    for name, constraint in (("experience_caption_versions", "uq_experience_caption_version"), ("experience_poster_versions", "uq_experience_poster_version")):
        columns = [sa.Column("id", sa.Integer(), primary_key=True), sa.Column("package_id", sa.Integer(), sa.ForeignKey("experience_packages.id", ondelete="CASCADE"), nullable=False), sa.Column("version", sa.Integer(), nullable=False), sa.Column("content_json", sa.JSON(), nullable=False), sa.Column("source_snapshot_json", sa.JSON(), nullable=False), sa.Column("status", sa.String(40), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("approved_at", sa.DateTime(timezone=True))]
        columns.append(sa.Column("platform", sa.String(40), nullable=False) if name == "experience_caption_versions" else sa.Column("export_path", sa.String()))
        op.create_table(name, *columns, sa.UniqueConstraint("package_id", "version", name=constraint))
        op.create_index(f"ix_{name}_package_id", name, ["package_id"])


def downgrade():
    for name in ("experience_poster_versions", "experience_caption_versions", "experience_packages", "experience_story_reviews"):
        op.drop_table(name)
