from datetime import datetime
from uuid import UUID
from typing import Annotated, Literal
from pydantic import Field, field_validator, model_validator
from src.domain.collections import (
    MemberInfo,
    SourceStatus,
    CollectionInput,
    SourceInput,
    DTO,
    Evidence,
    Policy,
    Receipt,
)


class LoginEmail(DTO):
    email: str = Field(
        max_length=254, pattern=r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,63}$"
    )

    @field_validator("email", mode="before")
    @classmethod
    def normalize(cls, value: str) -> str:
        return value.strip().lower() if isinstance(value, str) else value


class Verification(LoginEmail):
    code: str = Field(pattern=r"^[0-9]{6}$")
    second_factor: str = Field(default="", pattern=r"^(|[0-9]{6})$")


class Principal(DTO):
    id: str
    email: str
    admin: bool = False


class LoginSession(DTO):
    user: Principal
    token: str


class ChatEntry(DTO):
    role: Literal["user", "assistant"]
    text: str
    citations: list[Evidence] = Field(default_factory=list)


class ChatPage(DTO):
    entries: list[ChatEntry]
    before: str | None = None


class OpsTask(DTO):
    job: str
    stage: str
    status: str
    issues: list[str]
    cid: str
    asset_id: str | None = None


class ImportOptions(DTO):
    author_default: int
    author_max: int
    items_max: int
    upload_mb: int


class AccountUsage(DTO):
    imported: int
    import_limit: int
    questions: int
    question_limit: int


class Rename(DTO):
    name: str = Field(min_length=1, max_length=160, pattern=r"\S")


class UploadStart(DTO):
    key: UUID
    filename: str = Field(min_length=1, max_length=255)
    size: int = Field(gt=0)
    policy: Policy
    model: str | None = Field(default=None, max_length=160)


class UploadProgress(DTO):
    id: str
    received: int
    size: int
    chunk_bytes: int
    receipt: Receipt | None = None


class TicketText(DTO):
    text: str = Field(min_length=1, max_length=2000, pattern=r"\S")


class TicketView(DTO):
    id: str
    subject: str
    reply: str | None
    created: int


class MeterTotal(DTO):
    scene: str
    model: str
    calls: int
    complete: int
    measured: int
    input_tokens: int
    output_tokens: int


class DeviceSession(DTO):
    current: bool
    expires: int


class QueueSource(DTO):
    job: str
    collection_id: str
    url: str
    author_limit: int | None
    policy: Policy
    status: str
    message: str
    created: datetime


class QueueVideo(DTO):
    collection_id: str
    asset_id: str
    title: str
    status: str
    issues: list[str]


class QueueGroup(DTO):
    collection_id: str
    name: str
    report_status: str
    sources: list[QueueSource] = Field(default_factory=list)
    videos: list[QueueVideo] = Field(default_factory=list)


class QueuePage(DTO):
    groups: list[QueueGroup]
    more: bool


class BatchStart(DTO):
    folder_id: str | None = Field(default=None, min_length=1, max_length=128)
    key: UUID
    target: str | None = Field(default=None, min_length=1, max_length=128)
    new_collection: CollectionInput | None = None
    sources: list[SourceInput]
    filenames: list[Annotated[str, Field(min_length=1, max_length=255)]]

    @model_validator(mode="after")
    def target_and_items(self):
        if self.target and (self.new_collection or self.folder_id):
            raise ValueError("追加到已有资料集时请仅指定目标资料集")
        if not self.filenames and not self.sources:
            raise ValueError("请至少添加一项资料")
        return self


class BatchReceipt(DTO):
    id: str
    collection_id: str
    sources: list[str]
    filenames: list[str]
    created: int


class BatchState(BatchReceipt):
    source_states: list[SourceStatus]
    materials: list[MemberInfo]
