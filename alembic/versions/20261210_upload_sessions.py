"""Persist resumable upload positions and collection creation fingerprints."""

from alembic import op

revision = "20261210_upload_sessions"
down_revision = "20261209_library_lifecycle"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE collection ADD COLUMN create_signature VARCHAR")
    op.execute("""CREATE TABLE uploadsession (
      id VARCHAR PRIMARY KEY, collection_id VARCHAR NOT NULL REFERENCES collection(id) ON DELETE CASCADE,
      owner_id VARCHAR NOT NULL REFERENCES account(id), filename VARCHAR NOT NULL, size BIGINT NOT NULL,
      received BIGINT NOT NULL DEFAULT 0, expires BIGINT NOT NULL, policy VARCHAR NOT NULL, model VARCHAR,
      asset_id VARCHAR, job VARCHAR, status VARCHAR)""")
    op.execute("CREATE INDEX ix_uploadsession_owner_id ON uploadsession(owner_id)")
    op.execute("CREATE INDEX ix_uploadsession_expires ON uploadsession(expires)")


def downgrade():
    op.drop_table("uploadsession")
    op.drop_column("collection", "create_signature")
