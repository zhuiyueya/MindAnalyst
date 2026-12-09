"""Private library, authentication and audit records."""

from alembic import op

revision = "20261208_private_library"
down_revision = "20261208_author_import_limit"
branch_labels = None
depends_on = None


def upgrade():
    for statement in (
        "CREATE TABLE account (id VARCHAR PRIMARY KEY, email VARCHAR UNIQUE)",
        "INSERT INTO account (id) VALUES ('legacy-archive')",
        "ALTER TABLE collection ADD COLUMN owner_id VARCHAR REFERENCES account(id)",
        "UPDATE collection SET owner_id='legacy-archive'",
        "ALTER TABLE collection ALTER COLUMN owner_id SET NOT NULL",
        "CREATE INDEX ix_collection_owner_id ON collection(owner_id)",
        "ALTER TABLE collection ADD COLUMN single_video BOOLEAN NOT NULL DEFAULT false",
        "ALTER TABLE collection ADD COLUMN hidden BOOLEAN NOT NULL DEFAULT false",
        "UPDATE collection SET hidden=true WHERE id IN (SELECT author_collection_id FROM sourceimport WHERE author_collection_id<>collection_id)",
        "CREATE TABLE loginchallenge (email VARCHAR PRIMARY KEY, signature VARCHAR NOT NULL, expires BIGINT NOT NULL, attempts INT NOT NULL)",
        "CREATE TABLE accountsession (id VARCHAR PRIMARY KEY, account_id VARCHAR NOT NULL REFERENCES account(id), expires BIGINT NOT NULL, elevated BOOLEAN NOT NULL)",
        "CREATE INDEX ix_accountsession_account_id ON accountsession(account_id)",
        "CREATE TABLE usagebucket (key VARCHAR PRIMARY KEY, amount INT NOT NULL, expires BIGINT NOT NULL)",
        "CREATE INDEX ix_usagebucket_expires ON usagebucket(expires)",
        "CREATE TABLE conversationexchange (id VARCHAR PRIMARY KEY, collection_id VARCHAR NOT NULL REFERENCES collection(id), created BIGINT NOT NULL, question VARCHAR NOT NULL, reply VARCHAR NOT NULL, citations JSON NOT NULL)",
        "CREATE INDEX ix_conversationexchange_collection_id ON conversationexchange(collection_id)",
        "CREATE TABLE opsevent (id VARCHAR PRIMARY KEY, actor_id VARCHAR NOT NULL REFERENCES account(id), action VARCHAR NOT NULL, target VARCHAR NOT NULL, created BIGINT NOT NULL)",
    ):
        op.execute(statement)


def downgrade():
    for table in (
        "opsevent",
        "conversationexchange",
        "usagebucket",
        "accountsession",
        "loginchallenge",
    ):
        op.drop_table(table)
    op.drop_column("collection", "single_video")
    op.drop_column("collection", "hidden")
    op.drop_column("collection", "owner_id")
    op.drop_table("account")
