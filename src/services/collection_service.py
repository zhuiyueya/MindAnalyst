import asyncio
import subprocess
from functools import lru_cache
from pathlib import Path
from src.adapters.media import collection_media as media
from src.adapters.storage.service import StoredObjectRef
from src.core.config import settings
from src.domain.collections import (
    CollectionCard,
    CollectionInfo,
    CollectionInput,
    CollectionView,
    MemberInfo,
    Policy,
    Receipt,
    ReportText,
    Snapshot,
    SourcePart,
    VideoView,
    VisualProfile,
)
from src.models.collections import (
    Collection,
    CollectionReport,
    EvidenceDocument,
    MediaAsset,
    VideoAnalysis,
)
from src.repositories.collection_repo import (
    CollectionRepo,
    digest,
    evidence,
    repository,
)
from src.services.collection_analysis import (
    collection_model,
    grouped,
    key_for,
    storage,
    vectors,
    verified,
)


def visual_profiles() -> list[VisualProfile]:
    registry = collection_model().models
    default = registry.get_scene_model_id("collection.visual")
    return [
        VisualProfile(
            id=m.id,
            model=m.model_name,
            provider=m.provider,
            input_type=m.video_input,
            default=m.id == default,
        )
        for m in registry.models.values()
        if m.video_input != "none"
    ]


async def create(data: CollectionInput) -> CollectionInfo:
    async with repository() as repo:
        return CollectionInfo.model_validate(await repo.create(data))


async def list_collections() -> list[CollectionCard]:
    async with repository() as repo:
        return await repo.collections()


@lru_cache(maxsize=128)
def _preview(key: str, duration: float) -> media.SampledFrame:
    ref = StoredObjectRef(bucket=settings.MINIO_BUCKET_NAME, object_name=key)
    return media.preview_frame(storage().presign_get(ref).url, duration)


async def preview(cid: str, aid: str) -> media.SampledFrame:
    async with repository() as repo:
        asset = await repo.member_asset(cid, aid)
    return await asyncio.to_thread(_preview, asset.playback_key, asset.duration)


def as_snapshot(row: CollectionReport) -> Snapshot:
    return Snapshot(
        version=row.id,
        detail=row.detail,
        citations=row.citations,
        coverage=row.coverage,
        created=row.created,
    )


async def detail(cid: str) -> CollectionView:
    async with repository() as repo:
        col = await repo.require(Collection, cid)
        snap = await repo.snapshot(col.report_version)
        return CollectionView(
            **CollectionInfo.model_validate(col).model_dump(),
            members=await repo.members(cid),
            report=as_snapshot(snap) if snap else None,
            report_status=col.report_status,
        )


async def refresh_report(cid: str) -> Receipt:
    async with repository() as repo:
        await repo.dirty(cid)
        return Receipt(job=cid, status="pending")


async def snapshots(cid: str) -> list[Snapshot]:
    async with repository() as repo:
        await repo.require(Collection, cid)
        return [as_snapshot(s) for s in await repo.snapshot_list(cid)]


async def attach_file(
    cid: str,
    path: Path,
    title: str,
    author: str | None,
    policy: Policy | None,
    part: int = 1,
    source: SourcePart | None = None,
    visual_model: str | None = None,
) -> Receipt:
    async with repository() as repo:
        col = await repo.require(Collection, cid)
        policy = policy or col.policy
    chosen_model = visual_model or collection_model().models.get_scene_model_id(
        "collection.visual"
    )
    collection_model().scene("visual", chosen_model)
    try:
        info = await asyncio.to_thread(media.probe, path)
    except (ValueError, subprocess.CalledProcessError) as exc:
        raise ValueError("无法读取视频轨道或时长") from exc
    aid = await asyncio.to_thread(media.fingerprint, path)
    key = f"originals/{aid}/source" + (".mp4" if info.playable else "")
    playback = key if info.playable else f"originals/{aid}/playback.mp4"
    async with repository() as repo:
        exists = await repo.find(MediaAsset, aid)
    if not exists:
        await storage().put_file(str(path), key)
        if not info.playable:
            target = path.with_name("playback.mp4")
            await asyncio.to_thread(
                media.ffmpeg,
                path,
                [
                    "-map",
                    "0:v:0",
                    "-map",
                    "0:a:0?",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-movflags",
                    "+faststart",
                    str(target),
                ],
            )
            await storage().put_file(str(target), playback)
    asset = MediaAsset(
        id=aid, object_key=key, playback_key=playback, duration=info.duration
    )
    job = VideoAnalysis(
        id=key_for(aid, title, policy, chosen_model),
        asset_id=aid,
        title=title,
        policy=policy,
        visual_model=chosen_model,
    )
    async with repository() as repo:
        await repo.attach(cid, asset, job, author, part, direct=source is None)
        if source:
            await repo.save_source_member(
                source.source_id, aid, source.external_id, source.part
            )
        return Receipt(
            job=job.id,
            asset_id=aid,
            status=(await repo.require(VideoAnalysis, job.id)).status,
        )


async def retry(
    cid: str, aid: str, policy: Policy | None, visual_model: str | None = None
) -> Receipt:
    async with repository() as repo:
        member = await repo.member(cid, aid)
        asset = await repo.require(MediaAsset, aid)
        selected = policy or member.policy
        chosen_model = (
            visual_model
            or member.visual_model
            or collection_model().models.get_scene_model_id("collection.visual")
        )
        jid = key_for(aid, member.title, selected, chosen_model)
        job = VideoAnalysis(
            id=jid,
            asset_id=aid,
            title=member.title,
            policy=selected,
            visual_model=chosen_model,
        )
        await repo.attach(
            cid, asset, job, member.author, member.part, direct=member.direct
        )
        row = await repo.require(VideoAnalysis, jid)
        if row.status in {"failed", "partial"}:
            row.status = "queued"
        return Receipt(job=jid, asset_id=aid, status=row.status)


async def video(cid: str, aid: str) -> VideoView:
    async with repository() as repo:
        member = await repo.member(cid, aid)
        asset = await repo.require(MediaAsset, aid)
        url = (
            storage()
            .presign_get(
                StoredObjectRef(
                    bucket=settings.MINIO_BUCKET_NAME, object_name=asset.playback_key
                )
            )
            .url
        )
        docs = await repo.docs(member.job)
        if member.citations:
            member.citations = verified(
                member.citations,
                [d for d in docs if d.start is not None],
                member.detail,
            )
        return VideoView(
            **member.model_dump(),
            playback=url,
            notes=[evidence(d, aid) for d in docs if d.start is not None],
        )


def signature(
    col: Collection, members: list[MemberInfo], included: list[CollectionReport]
) -> str:
    return digest(
        "snapshot-v1",
        col.id,
        col.name,
        col.kind,
        [r.id for r in included],
        col.author,
        collection_model().scene("report").model_dump(),
        [m.model_dump() for m in members],
    )


async def publish_report(repo: CollectionRepo, col: Collection):
    members = await repo.members(col.id)
    if any(m.status in {"queued", "running"} for m in members):
        col = await repo.lock_collection(col.id)
        if any(m.status in {"queued", "running"} for m in await repo.members(col.id)):
            col.report_status = "waiting"
            return
        col.report_status = "pending"
        return
    included = await repo.included_reports(col.id)
    version = signature(col, members, included)
    prior = await repo.snapshot(version)
    if prior:
        col.report_version, col.report_status = version, "ready"
        return
    lines, originals = [], []
    for m in members:
        if not m.detail:
            continue
        docs = [d for d in await repo.docs(m.job) if d.id in m.citations]
        originals.extend(docs)
        refs = "\n".join(f"[{d.id}] {d.text}" for d in docs)
        lines.append(
            f"{m.title} P{m.part} 作者 {m.author or '未知'}\n{m.detail}\n原片证据\n{refs}"
        )
    if not lines:
        col.report_status = "waiting"
        return
    coverage = f"已纳入 {len(lines)}/{len(members)} 部作品，部分完成 {sum(m.status == 'partial' for m in members)} 部"
    for source_report in included:
        lines.append("收录的作者报告 " + source_report.detail)
    context = f"{col.kind} {col.name} 目标作者 {col.author or '无'}。{coverage}\n"
    outputs = [
        await collection_model().generate("report", context + block, ReportText)
        for block in grouped(lines)
    ]
    report = (
        outputs[0]
        if len(outputs) == 1
        else await collection_model().generate(
            "report",
            context + "\n".join(o.model_dump_json() for o in outputs),
            ReportText,
        )
    )
    report.citations = verified(report.citations, originals, report.detail)
    docs = [
        EvidenceDocument(
            id=digest(version, i)[:16],
            owner=version,
            kind="collection_report",
            text=report.detail[i : i + 1200],
        )
        for i in range(0, len(report.detail), 1200)
    ]
    await vectors(docs)
    col = await repo.lock_collection(col.id)
    if (
        signature(col, await repo.members(col.id), await repo.included_reports(col.id))
        != version
    ):
        col.report_status = "pending"
        return
    await repo.insert_once(
        CollectionReport(
            id=version,
            collection_id=col.id,
            detail=report.detail,
            citations=report.citations,
            coverage=coverage,
        )
    )
    await repo.replace_docs(version, docs)
    col.report_version, col.report_status = version, "ready"

    for parent_id in await repo.parent_collections(col.id):
        await repo.dirty(parent_id)


async def remove_member(cid: str, aid: str):
    async with repository() as repo:
        await repo.remove_direct(cid, aid)
