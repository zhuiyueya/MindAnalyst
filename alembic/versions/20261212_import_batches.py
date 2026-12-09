"""Create owner-scoped import receipts."""

from alembic import op

revision = "20261212_import_batches"
down_revision = "20261211_operations"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE importbatch (
        id VARCHAR PRIMARY KEY, owner_id VARCHAR NOT NULL REFERENCES account(id),
        collection_id VARCHAR NOT NULL REFERENCES collection(id) ON DELETE CASCADE,
        signature VARCHAR NOT NULL, sources JSON NOT NULL, filenames JSON NOT NULL, created BIGINT NOT NULL)""")
    op.execute(
        "CREATE INDEX ix_importbatch_collection_id ON importbatch(collection_id)"
    )


def downgrade():
    op.drop_table("importbatch")
