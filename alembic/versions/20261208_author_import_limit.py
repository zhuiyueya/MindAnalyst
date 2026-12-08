"""Store each author source's per-run work limit. Existing rows remain unlimited."""

from alembic import op

revision = "20261208_author_import_limit"
down_revision = "20261207_membership_origin"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE sourceimport ADD COLUMN IF NOT EXISTS author_limit INTEGER")


def downgrade():
    op.drop_column("sourceimport", "author_limit")
