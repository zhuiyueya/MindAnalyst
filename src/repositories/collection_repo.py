import hashlib
import json
from contextlib import asynccontextmanager
from typing import AsyncIterator, TypeVar
from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlmodel import SQLModel, select
from src.database.db import engine
from src.domain.collections import (
    CollectionCard,
    CollectionInput,
    Evidence,
    MemberInfo,
    Note,
    inline_evidence_ids,
)
from src.models.collections import (
    Collection,
    CollectionMember,
    CollectionReport,
    EvidenceDocument,
    MediaAsset,
    MediaWindow,
    SourceImport,
    SourceMember,
    VideoAnalysis,
)

T = TypeVar("T", bound=SQLModel)
sessions = async_sessionmaker(engine, expire_on_commit=False)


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

    async def insert_once(self, row: SQLModel):
        await self.db.execute(
            insert(type(row)).values(**row.model_dump()).on_conflict_do_nothing()
        )

    async def create(self, data: CollectionInput) -> Collection:
        row = Collection(**data.model_dump())
        self.db.add(row)
        await self.db.flush()
        return row

    async def collections(self) -> list[CollectionCard]:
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
            .group_by(Collection.id)
            .order_by(Collection.name, Collection.id)
        )
        return [
            CollectionCard(
                **row.model_dump(include={"id", "name", "kind", "author", "policy"}),
                report_status=row.report_status,
                video_count=count,
                duration=duration or 0,
                cover_asset=asset,
            )
            for row, count, duration, asset in await self.db.execute(stmt)
        ]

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
        )
        await self.db.execute(
            stmt.on_conflict_do_update(
                index_elements=["collection_id", "asset_id"],
                set_={
                    "analysis_id": analysis.id,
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
        await self.insert_once(
            SourceMember(
                source_id=source_id, asset_id=aid, external_id=external_id, part=part
            )
        )

    async def remove_source(self, cid: str, sid: str):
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
        await self.db.delete(source)
        await self.prune_members(cid)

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
        await self.db.execute(
            delete(CollectionMember).where(
                CollectionMember.collection_id == cid,
                CollectionMember.direct.is_(False),
                CollectionMember.asset_id.not_in(retained),
            )
        )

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

    async def cache(self, key: str, notes: list[Note]):
        await self.insert_once(
            MediaWindow(id=key, notes=[n.model_dump() for n in notes])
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
