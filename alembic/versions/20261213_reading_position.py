"""Keep the user's last reading position on their private collection."""

from alembic import op

revision = "20261213_reading_position"
down_revision = "20261212_import_batches"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE collection ADD COLUMN opened BIGINT NOT NULL DEFAULT 0")
    op.execute("ALTER TABLE collection ADD COLUMN last_asset VARCHAR")
    op.execute("ALTER TABLE collection ADD COLUMN last_second FLOAT NOT NULL DEFAULT 0")


def downgrade():
    for field in ("last_second", "last_asset", "opened"):
        op.drop_column("collection", field)
