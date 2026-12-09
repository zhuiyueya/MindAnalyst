"""Persist folder conversations alongside collection and video conversations."""

from alembic import op


revision = "20261218_folder_chat"
down_revision = "20261217_folder_report"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "ALTER TABLE conversationexchange ALTER COLUMN collection_id DROP NOT NULL"
    )
    op.execute("""ALTER TABLE conversationexchange ADD COLUMN folder_id VARCHAR
        REFERENCES libraryfolder(id) ON DELETE CASCADE,
        ADD CONSTRAINT ck_exchange_scope CHECK (
        (collection_id IS NOT NULL AND folder_id IS NULL) OR
        (folder_id IS NOT NULL AND collection_id IS NULL AND asset_id IS NULL))""")
    op.execute(
        "CREATE INDEX ix_exchange_folder ON conversationexchange(folder_id, created, id)"
    )
    op.execute("UPDATE conversationexchange SET created = created * 1000000")
    # The library migration gave legacy collection folders their original collection ID.
    op.execute("""INSERT INTO conversationexchange(id, folder_id, created, question, reply, citations)
        SELECT 'legacy-folder-' || e.id, f.id, e.created, e.question, e.reply, e.citations
        FROM conversationexchange e JOIN libraryfolder f ON f.id=e.collection_id
        JOIN collection c ON c.id=f.id AND c.owner_id=f.owner_id
        WHERE e.asset_id IS NULL""")


def downgrade():
    op.execute("DELETE FROM conversationexchange WHERE folder_id IS NOT NULL")
    op.execute("UPDATE conversationexchange SET created = created / 1000000")
    op.drop_constraint("ck_exchange_scope", "conversationexchange")
    op.drop_column("conversationexchange", "folder_id")
    op.execute(
        "ALTER TABLE conversationexchange ALTER COLUMN collection_id SET NOT NULL"
    )
