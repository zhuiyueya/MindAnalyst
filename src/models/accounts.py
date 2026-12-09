from sqlalchemy import BigInteger, CheckConstraint, Column, ForeignKeyConstraint, Index, JSON
from sqlmodel import SQLModel, Field
from src.models.models import generate_uuid


class Account(SQLModel, table=True):
    id: str = Field(default_factory=generate_uuid, primary_key=True)
    email: str | None = Field(default=None, unique=True)


class LoginChallenge(SQLModel, table=True):
    email: str = Field(primary_key=True)
    signature: str
    expires: int
    attempts: int = 0


class AccountSession(SQLModel, table=True):
    id: str = Field(primary_key=True)
    account_id: str = Field(foreign_key="account.id", index=True)
    expires: int
    elevated: bool = False


class UsageBucket(SQLModel, table=True):
    key: str = Field(primary_key=True)
    amount: int = 0
    expires: int = Field(index=True)


class ConversationExchange(SQLModel, table=True):
    __table_args__ = (
        ForeignKeyConstraint(
            ["collection_id", "asset_id"],
            ["collectionmember.collection_id", "collectionmember.asset_id"],
            name="fk_exchange_member",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "(collection_id IS NOT NULL AND folder_id IS NULL) OR (folder_id IS NOT NULL AND collection_id IS NULL AND asset_id IS NULL)",
            name="ck_exchange_scope",
        ),
        Index("ix_exchange_folder", "folder_id", "created", "id"),
        Index("ix_exchange_video", "collection_id", "asset_id", "created"),
    )
    asset_id: str | None = None
    id: str = Field(primary_key=True)
    collection_id: str | None = Field(
        default=None, foreign_key="collection.id", index=True
    )
    folder_id: str | None = Field(
        default=None, foreign_key="libraryfolder.id", ondelete="CASCADE"
    )
    created: int = Field(sa_column=Column(BigInteger, nullable=False))
    question: str
    reply: str
    citations: list = Field(sa_column=Column(JSON, nullable=False))


class OpsEvent(SQLModel, table=True):
    id: str = Field(default_factory=generate_uuid, primary_key=True)
    actor_id: str = Field(foreign_key="account.id")
    action: str
    target: str
    created: int


class PendingObject(SQLModel, table=True):
    id: str = Field(primary_key=True)
    object_key: str


class ImportReservation(SQLModel, table=True):
    id: str = Field(primary_key=True)
    expires: int = Field(index=True)


class UploadSession(SQLModel, table=True):
    id: str = Field(primary_key=True)
    collection_id: str = Field(foreign_key="collection.id", ondelete="CASCADE")
    owner_id: str = Field(foreign_key="account.id", index=True)
    filename: str
    size: int
    received: int = 0
    expires: int = Field(index=True)
    policy: str
    model: str | None = None
    asset_id: str | None = None
    job: str | None = None
    status: str | None = None


class SupportTicket(SQLModel, table=True):
    id: str = Field(default_factory=generate_uuid, primary_key=True)
    owner_id: str = Field(foreign_key="account.id", index=True)
    subject: str
    reply: str | None = None
    created: int


class ProviderUsage(SQLModel, table=True):
    id: str = Field(default_factory=generate_uuid, primary_key=True)
    scene: str
    model: str
    started: int = Field(index=True)
    elapsed_ms: int = 0
    input_tokens: int | None = None
    output_tokens: int | None = None
    status: str = "running"


class ImportBatch(SQLModel, table=True):
    id: str = Field(primary_key=True)
    owner_id: str = Field(foreign_key="account.id")
    collection_id: str = Field(
        foreign_key="collection.id", ondelete="CASCADE", index=True
    )
    signature: str
    sources: list = Field(sa_column=Column(JSON, nullable=False))
    filenames: list = Field(sa_column=Column(JSON, nullable=False))
    created: int
