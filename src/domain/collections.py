"""Validated contracts shared by the collection workflow, adapters and API."""

from uuid import UUID
from datetime import datetime
import re
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


Policy = Literal["auto", "on", "off"]
Track = Literal["subtitle", "asr", "visual"]
Kind = Literal["author", "topic"]


def inline_evidence_ids(text: str) -> list[str]:
    return re.findall(r"(?<![0-9a-f])[0-9a-f]{16}(?![0-9a-f])", text)


class DTO(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True, allow_inf_nan=False)


class CollectionInput(DTO):
    single_video: bool = False
    name: str = Field(min_length=1, max_length=160, pattern=r"\S")
    kind: Kind = "topic"
    author: str | None = Field(default=None, max_length=160)
    policy: Policy = "auto"

    @model_validator(mode="after")
    def require_author(self):
        if self.kind == "author" and not (self.author or "").strip():
            raise ValueError("作者资料集需要目标作者")
        return self


class FolderInput(DTO):
    name: str = Field(min_length=1, max_length=160, pattern=r"\S")


class FolderInfo(FolderInput):
    id: str


class FolderReportMember(DTO):
    collection_id: str
    asset_id: str
    job: str
    title: str
    author: str | None
    part: int
    status: str
    revision: int
    detail: str
    citations: list[str]


class FolderCitation(DTO):
    id: str
    collection_id: str
    asset_id: str
    title: str
    seconds: float


class FolderReportEdition(DTO):
    detail: str
    citations: list[FolderCitation] = Field(default_factory=list)


class FolderReport(DTO):
    status: Literal["ready", "available", "waiting", "empty", "unavailable"]
    total: int
    included: int
    processing: bool
    previous: FolderReportEdition | None = None
    detail: str = ""
    citations: list[FolderCitation] = Field(default_factory=list)


class FolderLocation(DTO):
    folder_id: str | None


class LibraryVideo(DTO):
    collection_id: str
    asset_id: str
    folder_id: str | None
    title: str
    author: str | None
    part: int
    duration: float
    status: str
    resume_second: float


class VisualProfile(DTO):
    id: str
    model: str
    provider: str
    input_type: str
    default: bool


class CollectionInfo(CollectionInput):
    id: str


class CollectionCard(CollectionInfo):
    opened: int = 0
    last_asset: str | None = None
    last_second: float = 0
    video_count: int
    duration: float
    cover_asset: str | None
    report_status: str


class Interval(DTO):
    start: float = Field(ge=0)
    end: float = Field(gt=0)

    @model_validator(mode="after")
    def ordered(self):
        if self.end <= self.start:
            raise ValueError("无效的时间区间")
        return self


class Cue(Interval):
    text: str = Field(min_length=1, pattern=r"\S")


class Note(Cue):
    track: Track
    approximate: bool = False


class Evidence(Note):
    collection_id: str | None = None
    id: str
    asset_id: str


class Probe(DTO):
    duration: float = Field(gt=0)
    audio: bool
    subtitle_index: int | None = None
    mime: str
    playable: bool


class Route(DTO):
    visual: bool
    reason: str = Field(min_length=1)


class VisualOutput(DTO):
    events: list[Cue] = Field(min_length=1)


class VideoReport(DTO):
    short: str = Field(min_length=1)
    detail: str = Field(min_length=1)
    citations: list[str] = Field(min_length=1)


class ReportText(DTO):
    detail: str = Field(min_length=1)
    citations: list[str] = Field(min_length=1)


class MemberInfo(DTO):
    asset_id: str
    title: str
    author: str | None
    part: int
    duration: float
    job: str
    status: str
    visual_model: str | None = None
    direct: bool = True
    policy: Policy
    reason: str
    issues: list[str]
    short: str
    detail: str
    citations: list[str]


class VideoView(MemberInfo):
    playback: str
    notes: list[Evidence]


class Snapshot(ReportText):
    version: str
    coverage: str
    created: datetime


class CollectionView(CollectionInfo):
    members: list[MemberInfo]
    report: Snapshot | None
    report_status: str


AuthorLimit = Annotated[
    int,
    Field(
        strict=True,
        ge=0,
        le=2147483647,
        description="每位作者的作品上限；0 表示全部可获取作品",
    ),
]


class SourceDefaults(DTO):
    author_limit: AuthorLimit


class SourceInput(DTO):
    author_limit: AuthorLimit | None = None
    url: str = Field(max_length=1024)
    policy: Policy | None = None


class Receipt(DTO):
    job: str
    status: str
    asset_id: str | None = None


class SourceReceipt(Receipt):
    author_limit: AuthorLimit | None = None


class Playback(DTO):
    asset_id: str
    seconds: float = Field(ge=0)


class Turn(DTO):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=8000)


class Question(DTO):
    viewed_asset_id: str | None = Field(default=None, max_length=128)
    message_id: UUID | None = None
    question: str = Field(min_length=1, max_length=4000)
    playback: Playback | None = None
    history: list[Turn] = Field(default_factory=list, max_length=12)


class Answer(DTO):
    text: str
    citations: list[Evidence]
    tools: list[str]


class SourcePart(DTO):
    source_id: str
    external_id: str
    part: int


class SourceStatus(SourceReceipt):
    policy: Policy
    created: datetime
    url: str
    message: str
    author_collection_id: str | None = None
