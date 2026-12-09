import hashlib
import json
import time
from src.models.accounts import UsageBucket, ImportReservation
from contextlib import asynccontextmanager
from typing import AsyncIterator, TypeVar
from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel, select
from src.database.db import engine
from src.core.config import settings
from src.domain.collections import (
    Playback,
    SourcePart,
    CollectionCard,
    CollectionInput,
    FolderInfo,
    FolderReportMember,
    LibraryVideo,
    Evidence,
    MemberInfo,
    Note,
    inline_evidence_ids,
)
from src.models.collections import (
    Collection,
    CollectionMember,
    DetachedAsset,
    CollectionReport,
    EvidenceDocument,
    LibraryFolder,
    MediaAsset,
    MediaWindow,
    SourceImport,
    SourceMember,
    VideoAnalysis,
)

T = TypeVar("T", bound=SQLModel)
sessions = async_sessionmaker(engine, expire_on_commit=False)

# Window producers call model metering through the application pool. Keep their
# long-lived PostgreSQL locks on separate connections so metering can proceed.
window_engine = create_async_engine(
    settings.DATABASE_URL,
    pool_size=settings.COLLECTION_WORKERS * 2,
    max_overflow=0,
    pool_timeout=None,
)
window_sessions = async_sessionmaker(window_engine, expire_on_commit=False)


@asynccontextmanager
async def window_repository(key: str) -> AsyncIterator["CollectionRepo"]:
    async with window_sessions.begin() as db:
        await db.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(key, 6)))
        )
        yield CollectionRepo(db)


def digest(*values: object) -> str:
    return hashlib.sha256(
        json.dumps(values, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()


class CollectionRepo:
    def __init__(self, session: AsyncSession):
        self.db = session

    async def find(self, model: type[T], key: str) -> T | None:
        return await self.db.get(model, key)

    def savepoint(self):
        return self.db.begin_nested()

    async def require(self, model: type[T], key: str) -> T:
        row = await self.db.get(model, key)
        if row is None:
            raise LookupError("记录不存在")
        return row

    async def lock_batch(self, key: str):
        await self.db.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(key, 5)))
        )

    async def lock_asset(self, aid: str):
        await self.db.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(aid, 4)))
        )

    async def reserve_import(
        self, owner: str, ticket: str, maximum: int, units: int
    ) -> bool:
        now = int(time.time())
        expires = (now // 86400 + 1) * 86400
        reservation = digest(owner, ticket, expires)
        first = await self.db.scalar(
            insert(ImportReservation)
            .values(id=reservation, expires=expires)
            .on_conflict_do_nothing()
            .returning(ImportReservation.id)
        )
        if not first:
            return True
        if units > maximum:
            return False
        stmt = insert(UsageBucket).values(
            key=digest("import:" + owner, now // 86400), amount=units, expires=expires
        )
        result = await self.db.scalar(
            stmt.on_conflict_do_update(
                index_elements=["key"],
                set_={"amount": UsageBucket.amount + units},
                where=UsageBucket.amount + units <= maximum,
            ).returning(UsageBucket.amount)
        )
        return result is not None

    async def insert_once(self, row: SQLModel):
        await self.db.execute(
            insert(type(row)).values(**row.model_dump()).on_conflict_do_nothing()
        )

    async def create(
        self, data: CollectionInput, owner: str, request_id: str | None
    ) -> Collection:
        row = Collection(**data.model_dump(), owner_id=owner)
        if request_id:
            row.id = digest("create", owner, request_id)
            row.create_signature = digest(data.model_dump())
            await self.insert_once(row)
            saved = await self.require(Collection, row.id)
            if (
                saved.create_signature
                and saved.create_signature != row.create_signature
            ):
                raise ValueError("同一导入编号对应的资料已变更")
            return saved
        self.db.add(row)
        await self.db.flush()
        return row

    async def collections(self, owner: str) -> list[CollectionCard]:
        stmt = (
            select(
                Collection,
                func.count(MediaAsset.id),
                func.sum(MediaAsset.duration),
                func.min(MediaAsset.id),
            )
            .outerjoin(
                CollectionMember, CollectionMember.collection_id == Collection.id
            )
            .outerjoin(MediaAsset, MediaAsset.id == CollectionMember.asset_id)
            .where(Collection.owner_id == owner, Collection.hidden.is_(False))
            .group_by(Collection.id)
            .order_by(Collection.opened.desc(), Collection.name, Collection.id)
        )
        return [
            CollectionCard(
                **row.model_dump(
                    include={
                        "id",
                        "name",
                        "kind",
                        "author",
                        "policy",
                        "single_video",
                        "opened",
                        "last_asset",
                        "last_second",
                    }
                ),
                report_status=row.report_status,
                video_count=count,
                duration=duration or 0,
                cover_asset=asset,
            )
            for row, count, duration, asset in await self.db.execute(stmt)
        ]

    async def folders(self, owner: str) -> list[FolderInfo]:
        rows = await self.db.execute(
            select(LibraryFolder.id, LibraryFolder.name)
            .where(LibraryFolder.owner_id == owner)
            .order_by(LibraryFolder.name, LibraryFolder.id)
        )
        return [FolderInfo.model_validate(row) for row in rows]

    async def require_folder(self, owner: str, key: str) -> LibraryFolder:
        folder = await self.find(LibraryFolder, key)
        if folder is None or folder.owner_id != owner:
            raise LookupError("文件夹不存在")
        return folder

    async def folder_report_members(
        self, owner: str, folder: str
    ) -> list[FolderReportMember]:
        m, j = CollectionMember, VideoAnalysis
        stmt = (
            select(
                m.collection_id,
                m.asset_id,
                m.analysis_id.label("job"),
                m.title,
                m.author,
                m.part,
                j.status,
                j.revision,
                j.detail,
                j.citations,
            )
            .join(Collection, Collection.id == m.collection_id)
            .join(j, j.id == m.analysis_id)
            .where(
                m.folder_id == folder,
                Collection.owner_id == owner,
                Collection.hidden.is_(False),
            )
            .order_by(m.collection_id, m.asset_id)
        )
        return [
            FolderReportMember.model_validate(row)
            for row in await self.db.execute(stmt)
        ]

    async def cited_documents(
        self, jobs: list[str], keys: set[str]
    ) -> list[EvidenceDocument]:
        if not keys:
            return []
        return list(
            await self.db.scalars(
                select(EvidenceDocument)
                .where(
                    EvidenceDocument.owner.in_(jobs),
                    EvidenceDocument.id.in_(keys),
                    EvidenceDocument.start.is_not(None),
                )
                .order_by(EvidenceDocument.start, EvidenceDocument.id)
            )
        )

    async def folder_passages(
        self,
        jobs: list[str],
        query: str,
        vector: list[float] | None,
        model: str | None,
        limit: int = 12,
    ) -> list[EvidenceDocument]:
        stmt = select(EvidenceDocument).where(
            EvidenceDocument.owner.in_(jobs), EvidenceDocument.start.is_not(None)
        )
        keyword = stmt.where(EvidenceDocument.text.contains(query, autoescape=True))
        hits = list(
            await self.db.scalars(keyword.order_by(EvidenceDocument.id).limit(limit))
        )
        if vector:
            similar = stmt.where(EvidenceDocument.embedding_model == model).order_by(
                EvidenceDocument.embedding.cosine_distance(vector)
            )
            hits.extend(await self.db.scalars(similar.limit(limit)))
        return list({d.id: d for d in hits}.values())[:limit]

    async def legacy_folder_snapshot(
        self, folder: LibraryFolder
    ) -> CollectionReport | None:
        # Only the migration from collections created folders sharing a collection ID.
        return await self.db.scalar(
            select(CollectionReport)
            .join(Collection, Collection.id == CollectionReport.collection_id)
            .where(
                Collection.id == folder.id,
                Collection.owner_id == folder.owner_id,
                Collection.hidden.is_(False),
            )
            .order_by(CollectionReport.created.desc(), CollectionReport.id.desc())
            .limit(1)
        )

    async def complete_folder_snapshot(
        self, folder: LibraryFolder, members: list[FolderReportMember]
    ) -> CollectionReport | None:
        # Migrated shelves have the same ID as their original analysis collection.
        if not members or any(m.collection_id != folder.id for m in members):
            return None
        col = await self.require(Collection, folder.id)
        if col.report_status != "ready" or not col.report_version:
            return None
        count = await self.db.scalar(
            select(func.count())
            .select_from(CollectionMember)
            .where(CollectionMember.collection_id == col.id)
        )
        if count != len(members) or await self.included_reports(col.id):
            return None
        return await self.snapshot(col.report_version)

    async def library_videos(self, owner: str, limit: int | None) -> list[LibraryVideo]:
        m = CollectionMember
        stmt = (
            select(
                m.collection_id,
                m.asset_id,
                m.folder_id,
                m.title,
                m.author,
                m.part,
                m.resume_second,
                MediaAsset.duration,
                VideoAnalysis.status,
            )
            .join(Collection, Collection.id == m.collection_id)
            .join(MediaAsset, MediaAsset.id == m.asset_id)
            .join(VideoAnalysis, VideoAnalysis.id == m.analysis_id)
            .where(Collection.owner_id == owner, Collection.hidden.is_(False))
            .order_by(m.activity.desc(), m.collection_id, m.asset_id)
        )
        if limit is not None:
            stmt = stmt.limit(limit)
        return [
            LibraryVideo.model_validate(row)
            for row in (await self.db.execute(stmt)).all()
        ]

    async def library_member(
        self, cid: str, aid: str, lock: bool = False
    ) -> CollectionMember:
        member = await self.db.get(CollectionMember, (cid, aid), with_for_update=lock)
        if not member:
            raise LookupError("资料集中没有这条视频")
        return member

    async def touch_video(self, cid: str, aid: str) -> CollectionMember:
        member = await self.library_member(cid, aid, lock=True)
        member.activity = time.time_ns() // 1000
        return member

    async def move_video(self, cid: str, aid: str, folder_id: str | None) -> None:
        member = await self.library_member(cid, aid, lock=True)
        if member.folder_id != folder_id:
            member.folder_id = folder_id
            member.activity = time.time_ns() // 1000

    async def remember(self, cid: str, playback: Playback | None):
        row = await self.lock_collection(cid)
        row.opened = int(time.time())
        if playback:
            asset = await self.member_asset(cid, playback.asset_id)
            member = await self.library_member(cid, asset.id, lock=True)
            member.resume_second = min(playback.seconds, asset.duration)
            row.last_asset, row.last_second = (
                asset.id,
                min(playback.seconds, asset.duration),
            )

    async def member_asset(self, cid: str, aid: str) -> MediaAsset:
        stmt = (
            select(MediaAsset)
            .join(CollectionMember, CollectionMember.asset_id == MediaAsset.id)
            .where(CollectionMember.collection_id == cid, MediaAsset.id == aid)
        )
        asset = await self.db.scalar(stmt)
        if asset is None:
            raise LookupError("资料集中没有这条视频")
        return asset

    async def attach(
        self,
        cid: str,
        asset: MediaAsset,
        analysis: VideoAnalysis,
        author: str | None,
        part: int,
        direct: bool = True,
    ) -> None:
        await self.insert_once(asset)
        await self.insert_once(analysis)
        await self.dirty(cid)
        stmt = insert(CollectionMember).values(
            collection_id=cid,
            asset_id=asset.id,
            analysis_id=analysis.id,
            title=analysis.title,
            author=author,
            part=part,
            direct=direct,
            folder_id=(await self.require(Collection, cid)).default_folder_id,
            activity=time.time_ns() // 1000,
        )
        await self.db.execute(
            stmt.on_conflict_do_update(
                index_elements=["collection_id", "asset_id"],
                set_={
                    "analysis_id": analysis.id,
                    "activity": stmt.excluded.activity,
                    "title": analysis.title,
                    "author": func.coalesce(
                        stmt.excluded.author, CollectionMember.author
                    ),
                    "part": part,
                    "direct": CollectionMember.direct | stmt.excluded.direct,
                },
            )
        )

    async def dirty(self, cid: str):
        row = await self.db.scalar(
            select(Collection).where(Collection.id == cid).with_for_update()
        )
        if row is None:
            raise LookupError("资料集不存在")
        row.report_status = "pending"
        row.report_version = None

    async def members(self, cid: str, aid: str | None = None) -> list[MemberInfo]:
        stmt = (
            select(CollectionMember, MediaAsset, VideoAnalysis)
            .join(MediaAsset, MediaAsset.id == CollectionMember.asset_id)
            .join(VideoAnalysis, VideoAnalysis.id == CollectionMember.analysis_id)
            .where(CollectionMember.collection_id == cid)
            .order_by(CollectionMember.title, MediaAsset.id)
        )
        if aid:
            stmt = stmt.where(MediaAsset.id == aid)
        members = [
            MemberInfo(
                asset_id=a.id,
                duration=a.duration,
                author=m.author,
                part=m.part,
                title=m.title,
                job=j.id,
                visual_model=j.visual_model,
                direct=m.direct,
                status=j.status,
                policy=j.policy,
                reason=j.reason,
                short=j.short,
                detail=j.detail,
                citations=j.citations,
                issues=j.issues,
            )
            for m, a, j in (await self.db.execute(stmt)).all()
        ]
        # Early reports sometimes placed additional evidence IDs only in the prose.
        # Match them to the same analysis and a timed record before exposing a link.
        candidates = {
            m.job: set(inline_evidence_ids(m.detail)).difference(m.citations)
            for m in members
        }
        extra_ids = {key for values in candidates.values() for key in values}
        if extra_ids:
            timed = (
                select(EvidenceDocument.owner, EvidenceDocument.id)
                .where(
                    EvidenceDocument.owner.in_(candidates),
                    EvidenceDocument.id.in_(extra_ids),
                    EvidenceDocument.start.is_not(None),
                )
                .order_by(EvidenceDocument.start, EvidenceDocument.id)
            )
            available = {m.job: m for m in members}
            for owner, key in await self.db.execute(timed):
                if key in candidates[owner]:
                    available[owner].citations.append(key)
        return members

    async def member(self, cid: str, aid: str) -> MemberInfo:
        rows = await self.members(cid, aid)
        if not rows:
            raise LookupError("资料集中没有这条视频")
        return rows[0]

    async def speech_at(self, cid: str, aid: str, seconds: float) -> list[Evidence]:
        """Resolve the active analysis within this collection, using half-open intervals."""
        stmt = (
            select(EvidenceDocument)
            .join(
                CollectionMember, CollectionMember.analysis_id == EvidenceDocument.owner
            )
            .where(
                CollectionMember.collection_id == cid,
                CollectionMember.asset_id == aid,
                EvidenceDocument.kind.in_(("subtitle", "asr")),
                EvidenceDocument.start <= seconds,
                EvidenceDocument.end > seconds,
            )
            .order_by(EvidenceDocument.start, EvidenceDocument.id)
        )
        return [evidence(doc, aid) for doc in await self.db.scalars(stmt)]

    async def docs(self, owner: str) -> list[EvidenceDocument]:
        return list(
            (
                await self.db.scalars(
                    select(EvidenceDocument)
                    .where(EvidenceDocument.owner == owner)
                    .order_by(EvidenceDocument.start, EvidenceDocument.id)
                )
            ).all()
        )

    async def replace_docs(self, owner: str, docs: list[EvidenceDocument]):
        await self.db.execute(
            delete(EvidenceDocument).where(EvidenceDocument.owner == owner)
        )
        self.db.add_all(docs)

    async def claim(self, model: type[T], field, states: tuple[str, ...]) -> T | None:
        candidates = select(model.id).where(field.in_(states))
        if model is VideoAnalysis:
            candidates = candidates.where(
                VideoAnalysis.id.in_(select(CollectionMember.analysis_id))
            )
        keys = (await self.db.scalars(candidates.order_by(model.id))).all()
        for key in keys:
            locked = await self.db.scalar(
                select(func.pg_try_advisory_xact_lock(func.hashtextextended(key, 1)))
            )
            if locked:
                return await self.db.scalar(
                    select(model).where(model.id == key, field.in_(states))
                )
        return None

    async def lock_collection(self, cid: str) -> Collection:
        row = await self.db.scalar(
            select(Collection)
            .where(Collection.id == cid)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if not row:
            raise LookupError("资料集不存在")
        return row

    async def save_source_member(
        self, source_id: str, aid: str, external_id: str, part: int
    ):
        stmt = insert(SourceMember).values(
            source_id=source_id,
            asset_id=aid,
            external_id=external_id,
            part=part,
        )
        await self.db.execute(
            stmt.on_conflict_do_update(
                index_elements=["source_id", "asset_id"],
                set_={
                    "part": stmt.excluded.part,
                    "external_id": stmt.excluded.external_id,
                },
            )
        )

    async def replace_public_version(
        self,
        cid: str,
        mirror: str | None,
        source: SourcePart,
        aid: str,
    ) -> None:
        # Older yt-dlp imports used BV..._pN (or just BV... for a single page).
        stale = list(
            await self.db.scalars(
                delete(SourceMember)
                .where(
                    SourceMember.source_id == source.source_id,
                    SourceMember.external_id.in_(
                        (source.external_id, f"{source.external_id}_p{source.part}")
                    ),
                    SourceMember.part == source.part,
                    SourceMember.asset_id != aid,
                )
                .returning(SourceMember.asset_id)
            )
        )
        if stale:
            await self.prune_members(cid)
            if mirror and mirror != cid:
                retained = (
                    select(SourceMember.asset_id)
                    .join(SourceImport, SourceImport.id == SourceMember.source_id)
                    .where(SourceImport.author_collection_id == mirror)
                )
                await self.db.execute(
                    delete(CollectionMember).where(
                        CollectionMember.collection_id == mirror,
                        CollectionMember.asset_id.in_(stale),
                        CollectionMember.asset_id.not_in(retained),
                    )
                )
                for old in stale:
                    await self.insert_once(DetachedAsset(id=old))
                await self.prune_members(mirror)

    async def remove_source(self, cid: str, sid: str) -> str | None:
        await self.dirty(cid)
        source = await self.db.scalar(
            select(SourceImport)
            .where(SourceImport.id == sid, SourceImport.collection_id == cid)
            .with_for_update()
        )
        if source is None:
            raise LookupError("来源不属于当前资料集")
        if source.status in ("running", "queued"):
            raise ValueError("来源任务进行中，请在结束后移除")
        await self.db.execute(delete(SourceMember).where(SourceMember.source_id == sid))
        mirror = source.author_collection_id
        await self.db.delete(source)
        await self.prune_members(cid)
        return mirror

    async def remove_direct(self, cid: str, aid: str):
        await self.dirty(cid)
        member = await self.db.get(CollectionMember, (cid, aid))
        if not member:
            raise LookupError("资料集中没有这条作品")
        member.direct = False
        await self.db.flush()
        await self.prune_members(cid)

    async def prune_members(self, cid: str):
        retained = (
            select(SourceMember.asset_id)
            .join(SourceImport, SourceImport.id == SourceMember.source_id)
            .where(SourceImport.collection_id == cid)
        )
        released = list(
            await self.db.scalars(
                delete(CollectionMember)
                .where(
                    CollectionMember.collection_id == cid,
                    CollectionMember.direct.is_(False),
                    CollectionMember.asset_id.not_in(retained),
                )
                .returning(CollectionMember.asset_id)
            )
        )
        for aid in released:
            await self.insert_once(DetachedAsset(id=aid))

        col = await self.require(Collection, cid)
        if col.last_asset and not await self.db.get(
            CollectionMember, (cid, col.last_asset)
        ):
            col.last_asset, col.last_second = None, 0

    async def parent_collections(self, cid: str) -> list[str]:
        return list(
            (
                await self.db.scalars(
                    select(SourceImport.collection_id)
                    .where(
                        SourceImport.author_collection_id == cid,
                        SourceImport.collection_id != cid,
                    )
                    .distinct()
                )
            ).all()
        )

    async def included_reports(self, cid: str) -> list[CollectionReport]:
        versions = (
            select(Collection.report_version)
            .join(SourceImport, SourceImport.author_collection_id == Collection.id)
            .where(SourceImport.collection_id == cid, Collection.id != cid)
        )
        return list(
            (
                await self.db.scalars(
                    select(CollectionReport)
                    .where(CollectionReport.id.in_(versions))
                    .order_by(CollectionReport.id)
                )
            ).all()
        )

    async def affected(self, job: str) -> list[str]:
        return list(
            (
                await self.db.scalars(
                    select(CollectionMember.collection_id)
                    .where(CollectionMember.analysis_id == job)
                    .order_by(CollectionMember.collection_id)
                )
            ).all()
        )

    async def cached(self, key: str) -> list[Note] | None:
        row = await self.db.get(MediaWindow, key)
        return [Note.model_validate(n) for n in row.notes] if row else None

    async def cache(
        self,
        key: str,
        asset_id: str,
        notes: list[Note],
        collection_id: str | None = None,
    ):
        await self.insert_once(
            MediaWindow(
                id=key,
                asset_id=asset_id,
                collection_id=collection_id,
                notes=[n.model_dump() for n in notes],
            )
        )

    async def sources(self, cid: str) -> list[SourceImport]:
        return list(
            (
                await self.db.scalars(
                    select(SourceImport)
                    .where(SourceImport.collection_id == cid)
                    .order_by(SourceImport.created.desc())
                )
            ).all()
        )

    async def snapshot(self, version: str | None) -> CollectionReport | None:
        return await self.db.get(CollectionReport, version) if version else None

    async def snapshot_list(self, cid: str) -> list[CollectionReport]:
        return list(
            (
                await self.db.scalars(
                    select(CollectionReport)
                    .where(CollectionReport.collection_id == cid)
                    .order_by(CollectionReport.created.desc())
                )
            ).all()
        )

    async def search(
        self,
        cid: str,
        query: str,
        vector: list[float],
        model: str,
        aid: str | None = None,
        limit: int = 12,
        author: str | None = None,
        track: str | None = None,
    ) -> list[EvidenceDocument]:
        col = await self.require(Collection, cid)
        owners = select(CollectionMember.analysis_id).where(
            CollectionMember.collection_id == cid
        )
        if author:
            owners = owners.where(CollectionMember.author == author)
        if aid:
            owners = owners.where(CollectionMember.asset_id == aid)
        scope = EvidenceDocument.owner.in_(owners)
        if not aid and not author and col.report_version:
            scope = scope | (EvidenceDocument.owner == col.report_version)
        stmt = select(EvidenceDocument).where(scope)
        if track:
            stmt = stmt.where(EvidenceDocument.kind == track)
        semantic = (
            stmt.where(EvidenceDocument.embedding_model == model)
            .order_by(EvidenceDocument.embedding.cosine_distance(vector))
            .limit(limit)
        )
        keyword = stmt.where(
            EvidenceDocument.text.contains(query, autoescape=True)
        ).limit(limit)
        rows = [
            *(await self.db.scalars(keyword)).all(),
            *(await self.db.scalars(semantic)).all(),
        ]
        return list({r.id: r for r in rows}.values())[:limit]


def evidence(doc: EvidenceDocument, aid: str) -> Evidence:
    return Evidence(
        id=doc.id,
        asset_id=aid,
        start=doc.start,
        end=doc.end,
        text=doc.text,
        track=doc.kind,
        approximate=doc.approximate,
    )


@asynccontextmanager
async def repository() -> AsyncIterator[CollectionRepo]:
    async with sessions.begin() as session:
        yield CollectionRepo(session)
