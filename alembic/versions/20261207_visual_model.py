"""Persist the selected visual provider profile for resumable jobs."""
from alembic import op

revision = "20261207_visual_model"
down_revision = "20261207_collections"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE videoanalysis ADD COLUMN IF NOT EXISTS visual_model VARCHAR")


def downgrade():
    op.drop_column("videoanalysis", "visual_model")
