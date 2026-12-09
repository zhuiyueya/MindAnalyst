"""Recover legacy single-video discussions with unambiguous original citations."""
from alembic import op


revision = "20261219_legacy_video_history"
down_revision = "20261218_folder_chat"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""INSERT INTO conversationexchange
        (id, collection_id, asset_id, created, question, reply, citations)
        SELECT 'legacy-video-' || e.id, e.collection_id, m.asset_id,
               e.created, e.question, e.reply, e.citations
        FROM conversationexchange e
        JOIN collection c ON c.id=e.collection_id AND c.single_video
        JOIN collectionmember m ON m.collection_id=c.id
        WHERE e.asset_id IS NULL AND json_array_length(e.citations)>0
        AND NOT EXISTS (SELECT FROM collectionmember other
            WHERE other.collection_id=c.id AND other.asset_id<>m.asset_id)
        AND NOT EXISTS (SELECT FROM json_array_elements(e.citations) ref
            WHERE ref->>'asset_id' IS DISTINCT FROM m.asset_id)""")


def downgrade():
    op.execute("DELETE FROM conversationexchange WHERE id LIKE 'legacy-video-%'")
