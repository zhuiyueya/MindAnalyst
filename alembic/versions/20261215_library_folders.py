"""Organize individual videos independently of their analysis collection."""

from alembic import op

revision = "20261215_library_folders"
down_revision = "20261214_window_scope"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE libraryfolder (
        id VARCHAR PRIMARY KEY, owner_id VARCHAR NOT NULL REFERENCES account(id),
        name VARCHAR NOT NULL)""")
    op.create_index("ix_libraryfolder_owner_id", "libraryfolder", ["owner_id"])
    op.execute(
        "ALTER TABLE collection ADD COLUMN default_folder_id VARCHAR REFERENCES libraryfolder(id) ON DELETE SET NULL"
    )
    op.execute(
        "ALTER TABLE collectionmember ADD COLUMN folder_id VARCHAR REFERENCES libraryfolder(id) ON DELETE SET NULL"
    )
    op.execute(
        "ALTER TABLE collectionmember ADD COLUMN activity BIGINT NOT NULL DEFAULT 0, ADD COLUMN resume_second FLOAT NOT NULL DEFAULT 0"
    )
    # Preserve existing multi-video shelves, including their displayed names.
    op.execute(
        "INSERT INTO libraryfolder SELECT id, owner_id, name FROM collection WHERE NOT hidden AND NOT single_video"
    )
    op.execute(
        "UPDATE collection SET default_folder_id=id WHERE NOT hidden AND NOT single_video"
    )
    op.execute("""UPDATE collectionmember m SET folder_id=c.default_folder_id,
        activity=CASE WHEN m.asset_id=c.last_asset OR c.single_video THEN c.opened*1000000 ELSE 0 END,
        resume_second=CASE WHEN m.asset_id=c.last_asset THEN c.last_second ELSE 0 END
        FROM collection c WHERE c.id=m.collection_id""")
    op.create_index("ix_collectionmember_activity", "collectionmember", ["activity"])


def downgrade():
    op.drop_index("ix_collectionmember_activity", table_name="collectionmember")
    for col in ("activity", "resume_second", "folder_id"):
        op.drop_column("collectionmember", col)
    op.drop_column("collection", "default_folder_id")
    op.drop_table("libraryfolder")
