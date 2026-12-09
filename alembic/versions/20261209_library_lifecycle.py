"""Track asset cleanup and per-user import reservations."""

from alembic import op

revision = "20261209_library_lifecycle"
down_revision = "20261208_private_library"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE mediawindow ADD COLUMN asset_id VARCHAR")
    op.execute("CREATE INDEX ix_mediawindow_asset_id ON mediawindow(asset_id)")
    op.execute(
        "CREATE TABLE pendingobject (id VARCHAR PRIMARY KEY, object_key VARCHAR NOT NULL)"
    )
    op.execute(
        "CREATE TABLE importreservation (id VARCHAR PRIMARY KEY, expires BIGINT NOT NULL)"
    )
    op.execute(
        "CREATE INDEX ix_importreservation_expires ON importreservation(expires)"
    )


def downgrade():
    op.drop_table("importreservation")
    op.drop_table("pendingobject")
    op.drop_column("mediawindow", "asset_id")
