import asyncio
from pathlib import Path
import time
from src.adapters.media import upload_spool as spool
from src.core.config import settings
from src.domain.account import UploadProgress, UploadStart
from src.domain.collections import Receipt
from src.models.accounts import UploadSession
from src.repositories import uploads as repo
from src.repositories.collection_repo import digest
from src.services.collection_service import attach_file


def progress(row: UploadSession) -> UploadProgress:
    receipt = (
        Receipt(job=row.job, asset_id=row.asset_id, status=row.status)
        if row.asset_id
        else None
    )
    return UploadProgress(
        id=row.id,
        received=row.received,
        size=row.size,
        chunk_bytes=settings.UPLOAD_CHUNK_MB * 1048576,
        receipt=receipt,
    )


async def start(owner: str, cid: str, data: UploadStart) -> UploadProgress:
    if data.size > settings.COLLECTION_UPLOAD_MB * 1048576:
        raise ValueError("视频超过上传大小限制")
    row = UploadSession(
        id=digest(owner, cid, str(data.key)),
        collection_id=cid,
        owner_id=owner,
        filename=Path(data.filename).name,
        size=data.size,
        policy=data.policy,
        model=data.model,
        expires=int(time.time()) + settings.UPLOAD_EXPIRY_S,
    )
    return progress(await repo.start(row, settings.UPLOAD_OPEN_LIMIT))


async def append(
    owner: str, cid: str, key: str, offset: int, chunk: bytes
) -> UploadProgress:
    async with repo.locked(owner, cid, key) as row:
        if (
            not chunk
            or offset < 0
            or offset + len(chunk) > row.size
            or len(chunk) > settings.UPLOAD_CHUNK_MB * 1048576
        ):
            raise ValueError("上传片段大小无效")
        if offset != row.received or row.asset_id:
            return progress(row)
        await asyncio.to_thread(spool.write, spool.Part(upload_id=key), offset, chunk)
        row.received += len(chunk)
        row.expires = int(time.time()) + settings.UPLOAD_EXPIRY_S
        return progress(row)


async def complete(owner: str, cid: str, key: str) -> Receipt:
    async with repo.locked(owner, cid, key) as row:
        previous = progress(row).receipt
        if previous:
            return previous
        if row.received != row.size:
            raise ValueError("视频仍未上传完成")
        result = await attach_file(
            cid,
            spool.local_file(spool.Part(upload_id=key)),
            row.filename,
            None,
            row.policy,
            visual_model=row.model,
            upload=True,
        )
        row.asset_id, row.job, row.status = result.asset_id, result.job, result.status
    await asyncio.to_thread(spool.discard, spool.Part(upload_id=key))
    return result


async def sweep():
    async with repo.expired() as keys:
        for key in keys:
            await asyncio.to_thread(spool.discard, spool.Part(upload_id=key))


async def cancel(owner: str, cid: str, key: str):
    async with repo.locked(owner, cid, key) as row:
        if not row.asset_id:
            row.expires = 0
