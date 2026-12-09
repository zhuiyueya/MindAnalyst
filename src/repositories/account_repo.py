import time
import hmac
from contextlib import asynccontextmanager
from typing import AsyncIterator
from src.domain.collections import Answer
from uuid import uuid4
from sqlalchemy import delete, func, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import select

from src.domain.account import DeviceSession, ChatEntry, ChatPage, OpsTask
from src.models.accounts import (
    Account,
    AccountSession,
    ConversationExchange,
    LoginChallenge,
    OpsEvent,
    UsageBucket,
    ImportReservation,
)
from src.models.collections import (
    Collection,
    CollectionMember,
    VideoAnalysis,
    SourceImport,
)
from src.repositories.collection_repo import CollectionRepo, sessions, digest


async def consume(key: str, limit: int, window: int, units: int = 1) -> bool:
    now = int(time.time())
    bucket = digest(key, now // window)
    async with sessions.begin() as db:
        if units > limit:
            return False
        stmt = insert(UsageBucket).values(
            key=bucket, amount=units, expires=(now // window + 1) * window
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["key"],
            set_={"amount": UsageBucket.amount + units},
            where=UsageBucket.amount + units <= limit,
        ).returning(UsageBucket.amount)
        return await db.scalar(stmt) is not None


async def issue_code(email: str, signature: str, expires: int):
    async with sessions.begin() as db:
        stmt = insert(LoginChallenge).values(
            email=email, signature=signature, expires=expires, attempts=0
        )
        await db.execute(
            stmt.on_conflict_do_update(
                index_elements=["email"],
                set_={
                    "signature": signature,
                    "expires": expires,
                    "attempts": 0,
                },
            )
        )
        now = int(time.time())
        for model in (UsageBucket, AccountSession, LoginChallenge, ImportReservation):
            await db.execute(delete(model).where(model.expires < now))


async def redeem(email: str, signature: str, attempts: int) -> bool:
    async with sessions.begin() as db:
        row = await db.get(LoginChallenge, email, with_for_update=True)
        if not row or row.expires <= time.time() or row.attempts >= attempts:
            return False
        row.attempts += 1
        if not hmac.compare_digest(row.signature, signature):
            return False
        await db.delete(row)
        return True


async def login(email: str, session_id: str, expires: int, elevated: bool) -> Account:
    async with sessions.begin() as db:
        await db.execute(
            insert(Account)
            .values(id=str(uuid4()), email=email)
            .on_conflict_do_nothing(index_elements=["email"])
        )
        user = (await db.scalars(select(Account).where(Account.email == email))).one()
        db.add(
            AccountSession(
                id=session_id, account_id=user.id, expires=expires, elevated=elevated
            )
        )
        return user


async def resolve(session_id: str) -> tuple[Account, bool] | None:
    async with sessions() as db:
        result = await db.execute(
            select(Account, AccountSession.elevated)
            .join(AccountSession)
            .where(
                AccountSession.id == session_id,
                AccountSession.expires > int(time.time()),
            )
        )
        row = result.one_or_none()
        return (row[0], row[1]) if row else None


async def logout(session_id: str):
    async with sessions.begin() as db:
        await db.execute(delete(AccountSession).where(AccountSession.id == session_id))


async def owned(user_id: str, cid: str) -> bool:
    async with sessions() as db:
        return (
            await db.scalar(
                select(Collection.id).where(
                    Collection.id == cid, Collection.owner_id == user_id
                )
            )
            is not None
        )


async def conversation(cid: str, asset_id: str | None = None) -> list[ChatEntry]:
    return (await conversation_page(cid, asset_id, limit=50)).entries


async def conversation_page(
    cid: str | None,
    asset_id: str | None = None,
    *,
    folder_id: str | None = None,
    before: str | None = None,
    limit: int = 20,
) -> ChatPage:
    e = ConversationExchange
    scope = (e.collection_id == cid, e.asset_id == asset_id, e.folder_id == folder_id)
    stmt = select(e).where(*scope)
    async with sessions() as db:
        if before:
            cursor = await db.scalar(stmt.where(e.id == before))
            if cursor is None:
                raise ValueError("历史消息位置无效，请刷新对话")
            stmt = stmt.where(tuple_(e.created, e.id) < (cursor.created, cursor.id))
        rows = (
            await db.scalars(
                stmt.order_by(e.created.desc(), e.id.desc()).limit(limit + 1)
            )
        ).all()
    entries = []
    for row in reversed(rows[:limit]):
        entries.extend(
            [
                ChatEntry(role="user", text=row.question),
                ChatEntry(role="assistant", text=row.reply, citations=row.citations),
            ]
        )
    return ChatPage(
        entries=entries, before=rows[limit - 1].id if len(rows) > limit else None
    )


async def tasks() -> list[OpsTask]:
    async with sessions() as db:
        rows = await db.execute(
            select(VideoAnalysis, func.min(CollectionMember.collection_id))
            .join(CollectionMember)
            .where(VideoAnalysis.status.in_(("failed", "partial", "running", "queued")))
            .group_by(VideoAnalysis.id)
            .order_by(VideoAnalysis.status, VideoAnalysis.id)
            .limit(100)
        )
        result = [
            OpsTask(
                job=j.id,
                cid=cid,
                asset_id=j.asset_id,
                stage="视频分析",
                status=j.status,
                issues=j.issues,
            )
            for j, cid in rows
        ]
        sources = await db.scalars(
            select(SourceImport)
            .where(SourceImport.status != "ready")
            .order_by(SourceImport.created.desc())
            .limit(100)
        )
        result.extend(
            OpsTask(
                job=j.id,
                cid=j.collection_id,
                stage="来源导入",
                status=j.status,
                issues=[j.message] if j.message else [],
            )
            for j in sources
        )
        return result


async def requeue(actor: str, job: str) -> bool:
    async with sessions.begin() as db:
        row = await db.get(VideoAnalysis, job, with_for_update=True) or await db.get(
            SourceImport, job, with_for_update=True
        )
        if not row or row.status not in ("partial", "failed"):
            return False
        row.status = "queued"
        db.add(
            OpsEvent(
                actor_id=actor, target=job, action="retry", created=int(time.time())
            )
        )
        return True


class ConversationRepo(CollectionRepo):
    async def existing(self, key: str) -> ConversationExchange | None:
        return await self.db.get(ConversationExchange, key)

    def save(
        self,
        key: str,
        cid: str | None,
        question: str,
        answer: Answer,
        asset_id: str | None = None,
        *,
        folder_id: str | None = None,
    ):
        self.db.add(
            ConversationExchange(
                id=key,
                collection_id=cid,
                question=question,
                asset_id=asset_id,
                reply=answer.text,
                folder_id=folder_id,
                created=time.time_ns() // 1000,
                citations=[c.model_dump() for c in answer.citations],
            )
        )


@asynccontextmanager
async def exchange(cid: str) -> AsyncIterator[ConversationRepo]:
    async with sessions.begin() as db:
        await db.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(cid, 3)))
        )
        yield ConversationRepo(db)


async def consumed(key: str, window: int) -> int:
    async with sessions() as db:
        row = await db.get(UsageBucket, digest(key, int(time.time()) // window))
        return row.amount if row else 0


async def devices(owner: str, current: str) -> list[DeviceSession]:
    async with sessions() as db:
        items = await db.scalars(
            select(AccountSession)
            .where(
                AccountSession.account_id == owner,
                AccountSession.expires > int(time.time()),
            )
            .order_by(AccountSession.expires.desc())
        )
        return [
            DeviceSession(current=item.id == current, expires=item.expires)
            for item in items
        ]


async def revoke_others(owner: str, current: str):
    async with sessions.begin() as db:
        await db.execute(
            delete(AccountSession).where(
                AccountSession.account_id == owner, AccountSession.id != current
            )
        )
