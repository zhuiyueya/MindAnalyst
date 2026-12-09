from contextlib import asynccontextmanager
from typing import AsyncIterator
from sqlalchemy import delete, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select
from src.models.accounts import (
    Account,
    AccountSession,
    ConversationExchange,
    PendingObject,
    UploadSession,
    SupportTicket,
)
from src.models.collections import (
    Collection,
    CollectionMember,
    CollectionReport,
    DetachedAsset,
    EvidenceDocument,
    LibraryFolder,
    MediaAsset,
    MediaWindow,
    SourceImport,
    SourceMember,
    VideoAnalysis,
)
from src.repositories.collection_repo import sessions, digest, repository


async def rename(owner: str, cid: str, name: str):
    async with sessions.begin() as db:
        row = await db.get(Collection, cid, with_for_update=True)
        if not row or row.owner_id != owner:
            raise LookupError("资料不存在")
        row.name = name


async def erase(owner: str, cid: str | None):
    async with sessions.begin() as db:
        account = await db.get(Account, owner, with_for_update=True)
        if not account:
            raise LookupError("账号不存在")
        scope = select(Collection.id).where(Collection.owner_id == owner)
        if cid:
            scope = scope.where(Collection.id == cid, Collection.hidden.is_(False))
        roots = list(await db.scalars(scope.with_for_update()))
        if cid and not roots:
            raise LookupError("资料不存在")
        children = (
            select(SourceImport.author_collection_id)
            .join(Collection, Collection.id == SourceImport.author_collection_id)
            .where(
                SourceImport.collection_id.in_(roots),
                Collection.hidden.is_(True),
                Collection.owner_id == owner,
            )
        )
        ids = set(roots) | set(await db.scalars(children))
        if ids:
            await remove_material(db, ids)
        if not cid:
            await db.execute(delete(LibraryFolder).where(LibraryFolder.owner_id == owner))
            await db.execute(
                delete(SupportTicket).where(SupportTicket.owner_id == owner)
            )
            await db.execute(
                delete(AccountSession).where(AccountSession.account_id == owner)
            )
            # Audit events retain an anonymous account reference.
            account.email = None


async def remove_source(cid: str, sid: str):
    async with repository() as repo:
        parent = await repo.lock_collection(cid)
        mirror_id = await repo.remove_source(cid, sid)
        if not mirror_id or mirror_id == cid:
            return
        child = await repo.lock_collection(mirror_id)
        if (
            child.hidden
            and child.owner_id == parent.owner_id
            and not await repo.parent_collections(mirror_id)
        ):
            await remove_material(repo.db, {mirror_id})


async def remove_material(db: AsyncSession, ids: set[str]):
    for cid in sorted(ids):
        locked = await db.scalar(
            select(func.pg_try_advisory_xact_lock(func.hashtextextended(cid, 3)))
        )
        if not locked:
            raise ValueError("对话正在生成，请在回复完成后删除")
    sources = list(
        await db.scalars(
            select(SourceImport)
            .where(SourceImport.collection_id.in_(ids))
            .with_for_update()
        )
    )
    assets = list(
        await db.scalars(
            select(CollectionMember.asset_id)
            .where(CollectionMember.collection_id.in_(ids))
            .distinct()
        )
    )
    # Serialize deletion against attach/re-import and the object cleanup worker.
    for aid in sorted(assets):
        await db.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(aid, 4)))
        )
    pending = (
        select(VideoAnalysis.id)
        .join(CollectionMember)
        .where(
            CollectionMember.collection_id.in_(ids),
            VideoAnalysis.status.in_(("queued", "running")),
        )
    )
    running_report = select(Collection.id).where(
        Collection.id.in_(ids), Collection.report_status == "running"
    )
    active_upload = select(UploadSession.id).where(
        UploadSession.collection_id.in_(ids), UploadSession.asset_id.is_(None)
    )
    if await db.scalar(active_upload):
        raise ValueError("资料有未完成的上传，请先完成或取消")
    if (
        any(s.status in ("queued", "running") for s in sources)
        or await db.scalar(pending)
        or await db.scalar(running_report)
    ):
        raise ValueError("资料仍在处理中，请在任务结束后删除")
    reports = select(CollectionReport.id).where(CollectionReport.collection_id.in_(ids))
    await db.execute(
        delete(EvidenceDocument).where(EvidenceDocument.owner.in_(reports))
    )
    await db.execute(
        delete(CollectionReport).where(CollectionReport.collection_id.in_(ids))
    )
    await db.execute(
        delete(ConversationExchange).where(ConversationExchange.collection_id.in_(ids))
    )
    await db.execute(
        delete(SourceMember).where(SourceMember.source_id.in_([s.id for s in sources]))
    )
    await db.execute(delete(SourceImport).where(SourceImport.collection_id.in_(ids)))
    await db.execute(
        delete(CollectionMember).where(CollectionMember.collection_id.in_(ids))
    )
    await db.execute(delete(Collection).where(Collection.id.in_(ids)))
    for aid in assets:
        await reclaim_asset(db, aid)


async def reclaim_asset(db: AsyncSession, aid: str):
    if await db.scalar(
        select(CollectionMember.asset_id)
        .where(CollectionMember.asset_id == aid)
        .limit(1)
    ):
        return
    analyses = select(VideoAnalysis.id).where(VideoAnalysis.asset_id == aid)
    await db.execute(
        delete(EvidenceDocument).where(EvidenceDocument.owner.in_(analyses))
    )
    await db.execute(delete(VideoAnalysis).where(VideoAnalysis.asset_id == aid))
    await db.execute(delete(MediaWindow).where(MediaWindow.asset_id == aid))
    asset = await db.get(MediaAsset, aid)
    for key in {asset.object_key, asset.playback_key}:
        await db.merge(PendingObject(id=digest(key), object_key=key))
    await db.delete(asset)


async def reclaim_detached_assets(db: AsyncSession):
    # Source removal and version refresh can release the last member while its
    # worker is still running. Retry collection after that worker commits.
    candidates = select(DetachedAsset.id).order_by(DetachedAsset.id).limit(8)
    for aid in list(await db.scalars(candidates)):
        if not await db.scalar(
            select(func.pg_try_advisory_xact_lock(func.hashtextextended(aid, 4)))
        ):
            continue
        if await db.scalar(
            select(CollectionMember.asset_id)
            .where(CollectionMember.asset_id == aid)
            .limit(1)
        ):
            await db.execute(delete(DetachedAsset).where(DetachedAsset.id == aid))
            continue
        jobs = await db.scalars(
            select(VideoAnalysis.id).where(VideoAnalysis.asset_id == aid)
        )
        busy = False
        for key in jobs:
            if not await db.scalar(
                select(func.pg_try_advisory_xact_lock(func.hashtextextended(key, 1)))
            ):
                busy = True
                break
        if not busy and await db.get(MediaAsset, aid):
            await reclaim_asset(db, aid)


@asynccontextmanager
async def pending_objects() -> AsyncIterator[list[str]]:
    async with sessions.begin() as db:
        await reclaim_detached_assets(db)
        rows = list(
            await db.scalars(
                select(PendingObject)
                .order_by(PendingObject.id)
                .limit(8)
                .with_for_update(skip_locked=True)
            )
        )
        keys = []
        for row in rows:
            # Object keys are immutable per material upload. Skip a key that became live again.
            if not await db.scalar(
                select(MediaAsset.id).where(
                    (MediaAsset.object_key == row.object_key)
                    | (MediaAsset.playback_key == row.object_key)
                )
            ):
                keys.append(row.object_key)
            await db.delete(row)
        yield keys
