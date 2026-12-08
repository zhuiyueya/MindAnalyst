"""Track direct membership independently from author and video link imports."""
from alembic import op

revision = "20261207_membership_origin"
down_revision = "20261207_visual_model"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE collectionmember ADD COLUMN IF NOT EXISTS direct BOOLEAN NOT NULL DEFAULT TRUE")


def downgrade():
    op.drop_column("collectionmember", "direct")
