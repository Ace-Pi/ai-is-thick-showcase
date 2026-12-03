"""Save independent annotation positions on each lesson poster."""

from alembic import op
import sqlalchemy as sa

revision = "20261102_0017"
down_revision = "20261019_0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("visual_concepts", sa.Column("annotation_layouts_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("visual_concepts") as batch:
        batch.drop_column("annotation_layouts_json")
