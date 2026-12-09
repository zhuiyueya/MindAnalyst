import asyncio
import logging
from uuid import uuid4
from pathlib import Path
from tempfile import TemporaryDirectory
from src.adapters.sources.bilibili.collection_video import canonical_url, download, public_parts
from src.adapters.sources.bilibili.service import BilibiliSourceService
from src.core.config import settings
from src.domain.collections import (
    SourceReceipt,
    SourceDefaults,
    SourceInput,
    SourcePart,
    SourceStatus,
)
from src.models.collections import Collection, SourceImport
from src.repositories import library_lifecycle
from src.repositories.collection_repo import CollectionRepo, digest, repository
from src.services.accounts import CapacityError
from src.services.collection_service import attach_file, attach_public_part
from src.services.collection_analysis import error_label


log = logging.getLogger(__name__)


def source_defaults() -> SourceDefaults:
    return SourceDefaults(author_limit=settings.BILIBILI_AUTHOR_IMPORT_LIMIT)


async def queue_source(
    cid: str, request: SourceInput, refresh: bool = False
) -> SourceReceipt:
    async with repository() as repo:
        return await enqueue(repo, cid, request, refresh)


async def enqueue(
    repo: CollectionRepo, cid: str, request: SourceInput, refresh: bool = False
) -> SourceReceipt:
    url = canonical_url(request.url)
    limit = request.author_limit
    if url.startswith("https://space.bilibili.com/"):
        if limit is None:
            # Older clients refresh unlimited sources without a limit field.
            limit = 0 if refresh else settings.BILIBILI_AUTHOR_IMPORT_LIMIT
    elif limit is not None:
        raise ValueError("作品数量只适用于作者主页链接")
    col = await repo.require(Collection, cid)
    if (
        col.owner_id
        and col.owner_id != "legacy-archive"
        and limit is not None
        and not 1 <= limit <= settings.PUBLIC_AUTHOR_MAX
    ):
        raise ValueError(f"每次可分析 1–{settings.PUBLIC_AUTHOR_MAX} 部作品")
    policy = request.policy or col.policy
    # Unlimited imports reuse the pre-limit task identity.
    jid = (
        digest("source", cid, url, policy, limit)
        if limit
        else digest("source", cid, url, policy)
    )
    if col.owner_id and col.owner_id != "legacy-archive":
        await repo.lock_collection(cid)
        existing = await repo.find(SourceImport, jid)
        if not existing or (refresh and existing.status == "ready") or existing.status in {"failed", "partial"}:
            ticket = digest(jid, "refresh", uuid4().hex) if refresh else jid
            if not await repo.reserve_import(
                col.owner_id, ticket, settings.DAILY_IMPORT_LIMIT, limit or 1
            ):
                raise CapacityError("今日导入额度不足，请缩小作品范围")
    await repo.insert_once(
        SourceImport(
            id=jid, collection_id=cid, url=url, policy=policy, author_limit=limit
        )
    )
    job = await repo.require(SourceImport, jid)
    if job.status in {"partial", "failed"} or (refresh and job.status == "ready"):
        job.status = "queued"
    return SourceReceipt(job=jid, status=job.status, author_limit=limit)


async def source_status(cid: str) -> list[SourceStatus]:
    async with repository() as repo:
        return [
            SourceStatus(
                job=s.id,
                status=s.status,
                url=s.url,
                author_limit=s.author_limit,
                policy=s.policy,
                created=s.created,
                message=s.message,
                author_collection_id=s.author_collection_id,
            )
            for s in await repo.sources(cid)
        ]


async def process_source(repo: CollectionRepo, job: SourceImport):
    urls = [job.url]
    if job.url.startswith("https://space.bilibili.com/"):
        result = await BilibiliSourceService().fetch_author_and_videos(
            job.url, limit=job.author_limit or 0
        )
        urls = list(dict.fromkeys(canonical_url(v.url) for v in result.videos))
        if job.author_limit:
            urls = urls[: job.author_limit]
        if not urls:
            raise ValueError("作者主页未取得可导入的作品")
        job.author = result.author.name
        parent = await repo.require(Collection, job.collection_id)
        if parent.kind == "author" and parent.author in {
            result.author.external_id,
            result.author.name,
        }:
            parent.author = result.author.name
            if parent.name == "作者 " + result.author.external_id:
                parent.name = result.author.name
            job.author_collection_id = parent.id
        if not job.author_collection_id:
            async with repository() as target:
                target_id = digest(
                    "author-source", job.collection_id, result.author.external_id
                )
                if job.author_limit:
                    target_id = digest(target_id, job.author_limit)
                await target.insert_once(
                    Collection(
                        id=target_id,
                        owner_id=parent.owner_id,
                        hidden=True,
                        kind="author",
                        name=job.author,
                        author=job.author,
                        policy=job.policy,
                    )
                )
                job.author_collection_id = target_id
    failures = []
    for url in urls:
        with TemporaryDirectory() as tmp:
            try:
                public = await asyncio.to_thread(public_parts, url)
                if public is not None:
                    for part in public:
                        await attach_public_part(
                            job.collection_id, job.author_collection_id, job.id, job.policy, part
                        )
                    continue
                # Unverified or nonstandard works can still use the existing private path.
                parts = await asyncio.to_thread(download, url, Path(tmp))
                for part in parts:
                    await attach_file(
                        job.collection_id,
                        part.path,
                        part.title,
                        part.author or job.author,
                        job.policy,
                        part.part,
                        source=SourcePart(
                            source_id=job.id,
                            external_id=part.external_id,
                            part=part.part,
                        ),
                    )
                    if (
                        job.author_collection_id
                        and job.author_collection_id != job.collection_id
                    ):
                        await attach_file(
                            job.author_collection_id,
                            part.path,
                            part.title,
                            part.author or job.author,
                            job.policy,
                            part.part,
                        )

            except Exception as exc:
                log.warning("Bilibili import %s failed: %s", job.id, error_label(exc))
                failures.append(f"{url} {error_label(exc)}")
    await repo.dirty(job.collection_id)
    job.status = "partial" if failures else "ready"
    job.message = f"已处理 {len(urls) - len(failures)}/{len(urls)} 个链接。" + " ".join(
        failures
    )


async def remove_source(cid: str, sid: str):
    await library_lifecycle.remove_source(cid, sid)
