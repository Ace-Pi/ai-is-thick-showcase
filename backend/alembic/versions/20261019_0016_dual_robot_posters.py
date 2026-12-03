"""Add an optional second robot to lesson visual concepts."""

from alembic import op
import sqlalchemy as sa


revision = "20261019_0016"
down_revision = "20261016_0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("visual_concepts") as batch:
        batch.add_column(sa.Column("secondary_robot_asset_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("secondary_robot_composition_json", sa.JSON(), nullable=True))
        batch.create_foreign_key(
            "fk_visual_concepts_secondary_robot_asset_id_assets",
            "assets", ["secondary_robot_asset_id"], ["id"], ondelete="RESTRICT",
        )
        batch.create_index("ix_visual_concepts_secondary_robot_asset_id", ["secondary_robot_asset_id"])


def downgrade() -> None:
    with op.batch_alter_table("visual_concepts") as batch:
        batch.drop_index("ix_visual_concepts_secondary_robot_asset_id")
        batch.drop_constraint("fk_visual_concepts_secondary_robot_asset_id_assets", type_="foreignkey")
        batch.drop_column("secondary_robot_composition_json")
        batch.drop_column("secondary_robot_asset_id")
