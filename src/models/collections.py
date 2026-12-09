from datetime import datetime, timezone
from sqlalchemy import BigInteger, Column, DateTime, JSON
from pgvector.sqlalchemy import Vector
from sqlmodel import Field, SQLModel

from src.models.models import generate_uuid


class LibraryFolder(SQLModel, table=True):
    report_signature: str | None = None
    report_body: str | None = None
    report_citations: list[str] | None = Field(default=None, sa_column=Column(JSON))
    id: str = Field(default_factory=generate_uuid, primary_key=True)
    owner_id: str = Field(foreign_key="account.id", index=True)
    name: str


class Collection(SQLModel, table=True):
    id: str = Field(default_factory=generate_uuid, primary_key=True)
    name: str
    owner_id: str = Field(foreign_key="account.id", index=True)
    opened: int = 0
    last_asset: str | None = None
    last_second: float = 0
    create_signature: str | None = None
    default_folder_id: str | None = Field(default=None, foreign_key="libraryfolder.id", ondelete="SET NULL")
    single_video: bool = False
    hidden: bool = False
    kind: str
    author: str | None = None
    policy: str = "auto"
    report_status: str = "waiting"
    report_version: str | None = None


class MediaAsset(SQLModel, table=True):
    id: str = Field(primary_key=True)  # Account-scoped upload fingerprint or verified public media version
    object_key: str
    playback_key: str
    duration: float


class DetachedAsset(SQLModel, table=True):
    id: str = Field(primary_key=True, foreign_key="mediaasset.id", ondelete="CASCADE")


class VideoAnalysis(SQLModel, table=True):
    id: str = Field(primary_key=True)  # fingerprint of inputs and task configuration
    asset_id: str = Field(foreign_key="mediaasset.id")
    policy: str
    title: str
    status: str = Field(default="queued", index=True)
    reason: str = ""
    short: str = ""
    detail: str = ""
    citations: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    issues: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    visual_model: str | None = None
    revision: int = 0


class CollectionMember(SQLModel, table=True):
    folder_id: str | None = Field(default=None, foreign_key="libraryfolder.id", ondelete="SET NULL", index=True)
    activity: int = Field(default=0, sa_column=Column(BigInteger, nullable=False, index=True))
    resume_second: float = 0
    collection_id: str = Field(foreign_key="collection.id", primary_key=True)
    asset_id: str = Field(foreign_key="mediaasset.id", primary_key=True)
    analysis_id: str = Field(foreign_key="videoanalysis.id", index=True)
    direct: bool = True
    title: str
    author: str | None = None
    part: int = 1


class EvidenceDocument(SQLModel, table=True):
    id: str = Field(primary_key=True)
    owner: str = Field(index=True)  # analysis ID or collection snapshot ID
    kind: str
    text: str
    start: float | None = None
    end: float | None = None
    approximate: bool = False
    embedding: list[float] | None = Field(default=None, sa_column=Column(Vector(384)))
    embedding_model: str | None = None


class MediaWindow(SQLModel, table=True):
    collection_id: str | None = Field(default=None, foreign_key="collection.id", ondelete="CASCADE", index=True)
    asset_id: str | None = Field(default=None, index=True)
    id: str = Field(primary_key=True)
    # Cached successful windows include an explicit empty (no speech) result.
    notes: list = Field(sa_column=Column(JSON))


class CollectionReport(SQLModel, table=True):
    id: str = Field(primary_key=True)
    collection_id: str = Field(foreign_key="collection.id", index=True)
    detail: str
    citations: list[str] = Field(sa_column=Column(JSON))
    coverage: str
    created: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class SourceImport(SQLModel, table=True):
    author_limit: int | None = None
    id: str = Field(primary_key=True)
    collection_id: str = Field(foreign_key="collection.id", index=True)
    url: str
    policy: str
    status: str = Field(default="queued", index=True)
    message: str = ""
    created: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    author: str | None = None
    author_collection_id: str | None = Field(default=None, foreign_key="collection.id")


class SourceMember(SQLModel, table=True):
    source_id: str = Field(foreign_key="sourceimport.id", primary_key=True)
    asset_id: str = Field(foreign_key="mediaasset.id", primary_key=True)
    external_id: str
    part: int
