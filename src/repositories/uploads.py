from contextlib import asynccontextmanager
import time
from typing import AsyncIterator
from sqlalchemy import func
from sqlmodel import select
from src.models.accounts import Account, UploadSession
from src.repositories.collection_repo import sessions


async def start(row: UploadSession, maximum: int) -> UploadSession:
    async with sessions.begin() as db:
        await db.get(Account, row.owner_id, with_for_update=True)
        old = await db.get(UploadSession, row.id)
        if old:
            if (old.size, old.filename, old.policy, old.model) != (
                row.size,
                row.filename,
                row.policy,
                row.model,
            ):
                raise ValueError("文件或分析选项已变化，请重新选择")
            return old
        count = await db.scalar(
            select(func.count())
            .select_from(UploadSession)
            .where(
                UploadSession.owner_id == row.owner_id,
                UploadSession.asset_id.is_(None),
                UploadSession.expires > time.time(),
            )
        )
        if count >= maximum:
            raise ValueError("进行中的上传较多，请先完成已有上传")
        db.add(row)
        return row


@asynccontextmanager
async def locked(owner: str, cid: str, key: str) -> AsyncIterator[UploadSession]:
    async with sessions.begin() as db:
        row = await db.get(UploadSession, key, with_for_update=True)
        if (
            not row
            or row.owner_id != owner
            or row.collection_id != cid
            or row.expires <= time.time()
        ):
            raise LookupError("上传已过期，请重新选择视频")
        yield row


@asynccontextmanager
async def expired() -> AsyncIterator[list[str]]:
    async with sessions.begin() as db:
        rows = list(
            await db.scalars(
                select(UploadSession)
                .where(UploadSession.expires < int(time.time()))
                .order_by(UploadSession.id)
                .limit(20)
                .with_for_update(skip_locked=True)
            )
        )
        yield [row.id for row in rows]
        for row in rows:
            await db.delete(row)
