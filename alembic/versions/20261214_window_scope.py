"""Scope interactive observations to a collection and queue detached media for cleanup."""

from alembic import op
import sqlalchemy as sa

revision = "20261214_window_scope"
down_revision = "20261213_reading_position"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "detachedasset",
        sa.Column(
            "id",
            sa.String(),
            sa.ForeignKey("mediaasset.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.add_column(
        "mediawindow",
        sa.Column(
            "collection_id",
            sa.String(),
            sa.ForeignKey("collection.id", ondelete="CASCADE"),
        ),
    )
    op.create_index("ix_mediawindow_collection_id", "mediawindow", ["collection_id"])


def downgrade():
    op.drop_table("detachedasset")
    op.drop_index("ix_mediawindow_collection_id", table_name="mediawindow")
    op.drop_column("mediawindow", "collection_id")
