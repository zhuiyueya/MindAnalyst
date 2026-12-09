"""Owner-scoped queue projections. Never load report bodies, transcripts or embeddings."""

from sqlalchemy import case, func, or_, select
from src.domain.account import QueueGroup, QueuePage, QueueSource, QueueVideo
from src.models.accounts import ImportBatch
from src.models.collections import (
    Collection,
    CollectionMember,
    SourceImport,
    VideoAnalysis,
)
from src.repositories.collection_repo import sessions


async def page(owner: str, focus: str | None, offset: int, limit: int) -> QueuePage:
    c, m, s, j = Collection, CollectionMember, SourceImport, VideoAnalysis
    latest_batch = (
        select(func.max(ImportBatch.created))
        .where(ImportBatch.collection_id == c.id)
        .scalar_subquery()
    )
    latest_source = (
        select(func.max(s.created)).where(s.collection_id == c.id).scalar_subquery()
    )
    has_material = select(m.asset_id).where(m.collection_id == c.id).exists()
    stmt = (
        select(c.id.label("collection_id"), c.name, c.report_status)
        .where(
            c.owner_id == owner,
            c.hidden.is_(False),
            or_(latest_source.is_not(None), has_material),
        )
        .order_by(
            case((c.id == focus, 0), else_=1),
            func.greatest(latest_batch, func.extract("epoch", latest_source))
            .desc()
            .nulls_last(),
            c.id,
        )
        .offset(offset)
        .limit(limit + 1)
    )
    async with sessions() as db:
        rows = (await db.execute(stmt)).all()
        groups = {
            row.collection_id: QueueGroup.model_validate(row) for row in rows[:limit]
        }
        if groups:
            ids = list(groups)
            sources = (
                select(
                    s.id.label("job"),
                    s.collection_id,
                    s.url,
                    s.author_limit,
                    s.policy,
                    s.status,
                    s.message,
                    s.created,
                )
                .where(s.collection_id.in_(ids))
                .order_by(s.created.desc(), s.id)
            )
            for row in await db.execute(sources):
                groups[row.collection_id].sources.append(
                    QueueSource.model_validate(row)
                )
            videos = (
                select(m.collection_id, m.asset_id, m.title, j.status, j.issues)
                .join(j, j.id == m.analysis_id)
                .where(m.collection_id.in_(ids))
                .order_by(m.collection_id, m.title, m.part, m.asset_id)
            )
            for row in await db.execute(videos):
                groups[row.collection_id].videos.append(QueueVideo.model_validate(row))
    return QueuePage(groups=list(groups.values()), more=len(rows) > limit)
