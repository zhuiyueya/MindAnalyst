"""Add video collections, source membership, material windows and versioned evidence."""

from alembic import op

revision = "20261207_collections"
down_revision = "20260210_make_segment_embedding_nullable"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE IF NOT EXISTS collection (
	id VARCHAR NOT NULL,
	name VARCHAR NOT NULL,
	kind VARCHAR NOT NULL,
	author VARCHAR,
	policy VARCHAR NOT NULL,
	report_status VARCHAR NOT NULL,
	report_version VARCHAR,
	PRIMARY KEY (id)
)""")
    op.execute("""CREATE TABLE IF NOT EXISTS mediaasset (
	id VARCHAR NOT NULL,
	object_key VARCHAR NOT NULL,
	playback_key VARCHAR NOT NULL,
	duration FLOAT NOT NULL,
	PRIMARY KEY (id)
)""")
    op.execute("""CREATE TABLE IF NOT EXISTS videoanalysis (
	id VARCHAR NOT NULL,
	asset_id VARCHAR NOT NULL,
	policy VARCHAR NOT NULL,
	title VARCHAR NOT NULL,
	status VARCHAR NOT NULL,
	reason VARCHAR NOT NULL,
	short VARCHAR NOT NULL,
	detail VARCHAR NOT NULL,
	citations JSON,
	issues JSON,
	revision INTEGER NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(asset_id) REFERENCES mediaasset (id)
)""")
    op.execute("""CREATE TABLE IF NOT EXISTS collectionmember (
	collection_id VARCHAR NOT NULL,
	asset_id VARCHAR NOT NULL,
	analysis_id VARCHAR NOT NULL,
	title VARCHAR NOT NULL,
	author VARCHAR,
	part INTEGER NOT NULL,
	PRIMARY KEY (collection_id, asset_id),
	FOREIGN KEY(collection_id) REFERENCES collection (id),
	FOREIGN KEY(asset_id) REFERENCES mediaasset (id),
	FOREIGN KEY(analysis_id) REFERENCES videoanalysis (id)
)""")
    op.execute("""CREATE TABLE IF NOT EXISTS evidencedocument (
	id VARCHAR NOT NULL,
	owner VARCHAR NOT NULL,
	kind VARCHAR NOT NULL,
	text VARCHAR NOT NULL,
	start FLOAT,
	"end" FLOAT,
	approximate BOOLEAN NOT NULL,
	embedding VECTOR(384),
	embedding_model VARCHAR,
	PRIMARY KEY (id)
)""")
    op.execute("""CREATE TABLE IF NOT EXISTS mediawindow (
	id VARCHAR NOT NULL,
	notes JSON,
	PRIMARY KEY (id)
)""")
    op.execute("""CREATE TABLE IF NOT EXISTS collectionreport (
	id VARCHAR NOT NULL,
	collection_id VARCHAR NOT NULL,
	detail VARCHAR NOT NULL,
	citations JSON,
	coverage VARCHAR NOT NULL,
	created TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(collection_id) REFERENCES collection (id)
)""")
    op.execute("""CREATE TABLE IF NOT EXISTS sourceimport (
	id VARCHAR NOT NULL,
	collection_id VARCHAR NOT NULL,
	url VARCHAR NOT NULL,
	policy VARCHAR NOT NULL,
	status VARCHAR NOT NULL,
	message VARCHAR NOT NULL,
	created TIMESTAMP WITH TIME ZONE NOT NULL,
	author VARCHAR,
	author_collection_id VARCHAR,
	PRIMARY KEY (id),
	FOREIGN KEY(collection_id) REFERENCES collection (id),
	FOREIGN KEY(author_collection_id) REFERENCES collection (id)
)""")
    op.execute("""CREATE TABLE IF NOT EXISTS sourcemember (
	source_id VARCHAR NOT NULL,
	asset_id VARCHAR NOT NULL,
	external_id VARCHAR NOT NULL,
	part INTEGER NOT NULL,
	PRIMARY KEY (source_id, asset_id),
	FOREIGN KEY(source_id) REFERENCES sourceimport (id),
	FOREIGN KEY(asset_id) REFERENCES mediaasset (id)
)""")
    op.execute(
        """CREATE INDEX IF NOT EXISTS ix_videoanalysis_status ON videoanalysis (status)"""
    )
    op.execute(
        """CREATE INDEX IF NOT EXISTS ix_collectionmember_analysis_id ON collectionmember (analysis_id)"""
    )
    op.execute(
        """CREATE INDEX IF NOT EXISTS ix_evidencedocument_owner ON evidencedocument (owner)"""
    )
    op.execute(
        """CREATE INDEX IF NOT EXISTS ix_collectionreport_collection_id ON collectionreport (collection_id)"""
    )
    op.execute(
        """CREATE INDEX IF NOT EXISTS ix_sourceimport_collection_id ON sourceimport (collection_id)"""
    )
    op.execute(
        """CREATE INDEX IF NOT EXISTS ix_sourceimport_status ON sourceimport (status)"""
    )


def downgrade():
    op.drop_table("sourcemember")
    op.drop_table("sourceimport")
    op.drop_table("collectionreport")
    op.drop_table("mediawindow")
    op.drop_table("evidencedocument")
    op.drop_table("collectionmember")
    op.drop_table("videoanalysis")
    op.drop_table("mediaasset")
    op.drop_table("collection")
