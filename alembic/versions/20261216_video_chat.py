"""Keep per-video discussions separate from the collection conversation."""

from alembic import op
import sqlalchemy as sa

revision = "20261216_video_chat"
down_revision = "20261215_library_folders"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "conversationexchange", sa.Column("asset_id", sa.String(), nullable=True)
    )
    op.create_foreign_key(
        "fk_exchange_member",
        "conversationexchange",
        "collectionmember",
        ["collection_id", "asset_id"],
        ["collection_id", "asset_id"],
        ondelete="CASCADE",
    )
    op.create_index(
        "ix_exchange_video",
        "conversationexchange",
        ["collection_id", "asset_id", "created"],
    )


def downgrade():
    op.drop_index("ix_exchange_video", table_name="conversationexchange")
    op.drop_constraint("fk_exchange_member", "conversationexchange", type_="foreignkey")
    op.drop_column("conversationexchange", "asset_id")
