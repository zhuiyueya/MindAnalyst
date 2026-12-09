"""Cache a synthesized report for the current contents of a library folder."""

from alembic import op
import sqlalchemy as sa

revision = "20261217_folder_report"
down_revision = "20261216_video_chat"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("libraryfolder", sa.Column("report_signature", sa.String()))
    op.add_column("libraryfolder", sa.Column("report_body", sa.String()))
    op.add_column("libraryfolder", sa.Column("report_citations", sa.JSON()))
    op.create_index("ix_collectionmember_folder_id", "collectionmember", ["folder_id"])


def downgrade():
    op.drop_index("ix_collectionmember_folder_id", table_name="collectionmember")
    for field in ("report_citations", "report_body", "report_signature"):
        op.drop_column("libraryfolder", field)
