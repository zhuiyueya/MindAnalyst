"""Support conversations and provider usage metering."""

from alembic import op

revision = "20261211_operations"
down_revision = "20261210_upload_sessions"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE supportticket (id VARCHAR PRIMARY KEY, owner_id VARCHAR NOT NULL REFERENCES account(id),
      subject VARCHAR NOT NULL, reply VARCHAR, created BIGINT NOT NULL)""")
    op.execute("CREATE INDEX ix_supportticket_owner_id ON supportticket(owner_id)")
    op.execute("""CREATE TABLE providerusage (id VARCHAR PRIMARY KEY, scene VARCHAR NOT NULL, model VARCHAR NOT NULL,
        started BIGINT NOT NULL, elapsed_ms INT NOT NULL DEFAULT 0, input_tokens INT, output_tokens INT, status VARCHAR NOT NULL)""")
    op.execute("CREATE INDEX ix_providerusage_started ON providerusage(started)")


def downgrade():
    op.drop_table("providerusage")
    op.drop_table("supportticket")
