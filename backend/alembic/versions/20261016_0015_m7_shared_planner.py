"""M7.4 Experience publication and shared content planning."""
from alembic import op
import sqlalchemy as sa


revision = "20261016_0015"
down_revision = "20261014_0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "experience_publications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("package_id", sa.Integer(), sa.ForeignKey("experience_packages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("platform", sa.String(length=40), nullable=False, server_default="linkedin"),
        sa.Column("url", sa.String(length=2000), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("package_id", "platform", name="uq_experience_publication_package_platform"),
    )
    op.create_index("ix_experience_publications_package_id", "experience_publications", ["package_id"])

    op.create_table(
        "content_schedule_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("track", sa.String(length=40), nullable=False),
        sa.Column("content_package_id", sa.Integer(), sa.ForeignKey("content_packages.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("experience_package_id", sa.Integer(), sa.ForeignKey("experience_packages.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("planned_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="planned"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(track = 'general_lesson' AND content_package_id IS NOT NULL AND experience_package_id IS NULL) "
            "OR (track = 'personal_experience' AND experience_package_id IS NOT NULL AND content_package_id IS NULL)",
            name="ck_schedule_track_package",
        ),
        sa.CheckConstraint("status IN ('planned', 'published')", name="ck_schedule_status"),
        sa.UniqueConstraint("content_package_id", name="uq_schedule_content_package"),
        sa.UniqueConstraint("experience_package_id", name="uq_schedule_experience_package"),
    )
    op.create_index("ix_schedule_status_date", "content_schedule_entries", ["status", "planned_date"])


def downgrade() -> None:
    op.drop_index("ix_schedule_status_date", table_name="content_schedule_entries")
    op.drop_table("content_schedule_entries")
    op.drop_index("ix_experience_publications_package_id", table_name="experience_publications")
    op.drop_table("experience_publications")
