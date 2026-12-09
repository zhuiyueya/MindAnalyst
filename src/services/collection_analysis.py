"""Process a single immutable media version and publish both evidence tracks atomically."""

import asyncio
import logging
import re
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from collections.abc import Awaitable, Callable
from src.adapters.asr.service import ASRService
from src.adapters.embedding.service import EmbeddingService
from src.services.operations import collection_model
from src.adapters.media import collection_media as media
from src.adapters.storage.service import StorageService, StoredObjectRef
from src.core.config import settings
from pydantic import ValidationError
from src.domain.collections import (
    Cue,
    Interval,
    Note,
    Policy,
    Route,
    VideoReport,
    VisualOutput,
    inline_evidence_ids,
)
from src.models.collections import EvidenceDocument, MediaAsset, VideoAnalysis
from src.repositories.collection_repo import CollectionRepo, digest, repository, window_repository

log = logging.getLogger(__name__)
storage = lru_cache(maxsize=1)(StorageService)
asr = lru_cache(maxsize=1)(ASRService)
embedder = lru_cache(maxsize=1)(EmbeddingService)
embedding_lock = asyncio.Lock()


def error_label(exc: Exception) -> str:
    # SDK exceptions may embed request data, headers or signed URLs.
    if isinstance(exc, ValidationError):
        return "响应数据格式无效"
    status = getattr(exc, "status_code", None)
    code = str(getattr(exc, "code", "") or "")
    if status:
        return f"HTTP {status}" + (
            f" ({code})" if re.fullmatch(r"[a-zA-Z0-9_-]{1,32}", code) else ""
        )
    return (
        str(exc)[:180]
        if isinstance(exc, (ValueError, LookupError))
        else type(exc).__name__
    )


def key_for(
    asset: str, title: str, policy: Policy, visual_model: str | None = None
) -> str:
    scenes = [
        collection_model()
        .scene(s, visual_model if s == "visual" else None)
        .model_dump()
        for s in ["route", "visual", "video"]
    ]
    return digest(
        "collection-v1",
        asset,
        title,
        policy,
        visual_model,
        scenes,
        settings.ASR_MODEL,
        settings.ASR_PROVIDER,
        settings.ASR_BASE_URL,
        settings.COLLECTION_ASR_WINDOW_S,
        settings.COLLECTION_SUBTITLE_GAP_S,
        settings.COLLECTION_VISUAL_WINDOW_S,
        settings.COLLECTION_VISUAL_WIDTH,
        settings.COLLECTION_VISUAL_FPS,
        settings.EMBEDDING_MODEL_NAME,
    )


def windows(start: float, end: float, size: int, overlap: int = 0):
    if size <= overlap or size <= 0:
        raise ValueError("切片时长配置无效")
    while start < end:
        stop = min(start + size, end)
        yield Interval(start=start, end=stop)
        if stop == end:
            break
        start = stop - overlap


def missing_speech(cues: list[Cue], duration: float) -> list[Interval]:
    if not cues:
        return [Interval(start=0, end=duration)]
    cursor, missing = 0.0, []
    for cue in sorted(cues, key=lambda c: c.start):
        if cue.start - cursor >= settings.COLLECTION_SUBTITLE_GAP_S:
            missing.append(Interval(start=cursor, end=cue.start))
        cursor = max(cursor, cue.end)
    if duration - cursor >= settings.COLLECTION_SUBTITLE_GAP_S:
        missing.append(Interval(start=cursor, end=duration))
    return missing


def fixed_route(policy: Policy, has_text: bool) -> Route | None:
    if policy != "auto":
        return Route(
            visual=policy == "on",
            reason="用户选择全部开启" if policy == "on" else "用户选择全部关闭",
        )
    if not has_text:
        return Route(visual=True, reason="缺少语音笔记，使用画面记录")
    return None


async def cached_window(
    key: str,
    asset_id: str,
    produce: Callable[[], Awaitable[list[Note]]],
    collection_id: str | None = None,
) -> list[Note]:
    async with window_repository(key) as repo:
        cached = await repo.cached(key)
        if cached is not None:
            return cached
        result = await produce()
        await repo.cache(key, asset_id, result, collection_id)
        return result


async def transcribe(path: Path, w: Interval) -> list[Note]:
    target = path.with_name("audio.mp3")
    await asyncio.to_thread(
        media.ffmpeg, path, ["-vn", "-ac", "1", "-ar", "16000", str(target)], w
    )
    result = await asr().transcribe_file(str(target), language="zh")
    notes = []
    for seg in result.segments:
        start, end = (
            max(w.start, w.start + seg.start_s),
            min(w.end, w.start + seg.end_s),
        )
        if end > start and seg.text.strip():
            notes.append(
                Note(track="asr", start=start, end=end, text=seg.text, approximate=True)
            )
    if not notes and result.text.strip():
        notes.append(
            Note(track="asr", **w.model_dump(), text=result.text, approximate=True)
        )
    return notes


async def observe(
    path: Path, w: Interval, question: str = "", model_id: str | None = None
) -> list[Note]:
    clip = path.with_name(f"window-{w.start:.3f}.mp4")
    await asyncio.to_thread(media.visual_clip, path, clip, w, detailed=bool(question))
    async with collection_model().visual_limit(model_id):
        output = await collection_model().generate(
            "visual",
            f"片内时长 {w.end - w.start:.2f} 秒。{question}",
            VisualOutput,
            clip,
            model_id=model_id,
        )
    notes = []
    for event in output.events:
        start, end = w.start + event.start, min(w.end, w.start + event.end)
        if start < end:
            notes.append(
                Note(
                    track="visual",
                    start=start,
                    end=end,
                    text=event.text,
                    approximate=True,
                )
            )
    if not notes:
        raise ValueError("模型未返回片内有效时间")
    return notes


def intelligible(text: str) -> bool:
    words = "".join(c for c in text if c.isalnum())
    if not words:
        return False
    return "🎼" not in text or len(words) > 3


async def collect_notes(
    path: Path,
    job: VideoAnalysis,
    issues: list[str],
    publish_speech: Callable[[list[Note]], Awaitable[None]] | None = None,
) -> list[Note]:
    info = await asyncio.to_thread(media.probe, path)
    try:
        cues = await asyncio.to_thread(media.subtitles, path, info)
    except Exception as exc:
        issues.append("字幕提取失败 " + error_label(exc))
        cues = []
    notes = [Note(**c.model_dump(), track="subtitle") for c in cues]
    if info.audio:
        for gap in missing_speech(cues, info.duration):
            for w in windows(gap.start, gap.end, settings.COLLECTION_ASR_WINDOW_S):
                key = digest(
                    "speech-v1",
                    job.asset_id,
                    settings.ASR_PROVIDER,
                    settings.ASR_BASE_URL,
                    settings.ASR_MODEL,
                    w.start,
                    w.end,
                )
                try:
                    notes.extend(await cached_window(key, job.asset_id, lambda: transcribe(path, w)))
                except Exception as exc:
                    issues.append(f"ASR {w.start:.0f}–{w.end:.0f}s {error_label(exc)}")
    # SenseVoice may emit only music/punctuation (or isolated filler sounds) over a music bed.
    # Preserve the raw provider windows in cache; these do not establish intelligible speech.
    notes = [n for n in notes if n.track != "asr" or intelligible(n.text)]
    if not notes:
        issues.append(
            "没有音轨"
            if not info.audio
            else ("语音笔记不可用" if issues else "未检测到讲话")
        )
    if notes and publish_speech:
        await publish_speech(notes)
    route = fixed_route(job.policy, bool(notes))
    if route is None:
        sample = [notes[i].text for i in range(0, len(notes), max(1, len(notes) // 10))]
        try:
            route = await collection_model().generate(
                "route", job.title + "\n" + "\n".join(sample), Route
            )
        except Exception as exc:
            route = Route(
                visual=True, reason="分类失败，按混合类型处理 " + error_label(exc)
            )
    job.reason = route.reason
    if route.visual:
        scene = collection_model().scene("visual", job.visual_model)
        spans = list(windows(0, info.duration, scene.window_seconds, 1))

        async def analyze_window(w: Interval) -> tuple[list[Note], str | None]:
            key = digest(
                "visual-v1",
                job.asset_id,
                scene.model_dump(),
                settings.COLLECTION_VISUAL_FPS,
                settings.COLLECTION_VISUAL_WIDTH,
                w.start,
                w.end,
            )
            try:
                found = await cached_window(
                    key, job.asset_id, lambda: observe(path, w, model_id=job.visual_model)
                )
                return found, None
            except Exception as exc:
                return [], f"画面 {w.start:.0f}–{w.end:.0f}s {error_label(exc)}"

        model = collection_model().models.get_model_config(
            job.visual_model
            or collection_model().models.get_scene_model_id("collection.visual")
        )
        width = model.concurrency if model else 1
        for i in range(0, len(spans), width):
            results = await asyncio.gather(
                *(analyze_window(w) for w in spans[i : i + width])
            )
            for found, error in results:
                if error:
                    issues.append(error)
                for n in found:
                    if not any(
                        old.track == "visual"
                        and old.text == n.text
                        and old.end >= n.start
                        and old.start <= n.end
                        for old in notes
                    ):
                        notes.append(n)
    return sorted(notes, key=lambda n: n.start)


async def vectors(docs: list[EvidenceDocument]):
    if docs:
        async with embedding_lock:
            batch = await asyncio.to_thread(
                embedder().embed_texts, [d.text for d in docs]
            )
        for doc, vec in zip(docs, batch.vectors, strict=True):
            if vec.dim != 384:
                raise ValueError("当前索引需要 384 维 embedding")
            doc.embedding, doc.embedding_model = vec.values, vec.model


def grouped(lines: list[str]):
    parts, size = [], 0
    for line in lines:
        if parts and size + len(line) > settings.COLLECTION_REPORT_CHARS:
            yield "\n".join(parts)
            parts, size = [], 0
        parts.append(line)
        size += len(line)
    if parts:
        yield "\n".join(parts)


async def video_report(docs: list[EvidenceDocument], context: str) -> VideoReport:
    lines = [f"[{d.id}] {d.start:.1f}–{d.end:.1f} {d.kind} {d.text}" for d in docs]
    reports = [
        await collection_model().generate("video", context + block, VideoReport)
        for block in grouped(lines)
    ]
    report = (
        reports[0]
        if len(reports) == 1
        else await collection_model().generate(
            "video",
            context + "\n".join(r.model_dump_json() for r in reports),
            VideoReport,
        )
    )
    report.citations = verified(report.citations, docs, report.detail)
    return report


def verified(ids: list[str], docs: list[EvidenceDocument], body: str = "") -> list[str]:
    valid = {d.id for d in docs}
    inline = inline_evidence_ids(body)
    result = list(dict.fromkeys(i for i in [*ids, *inline] if i in valid))
    if not result:
        raise ValueError("报告缺少可核对的原片引用")
    return result


def evidence_documents(job: VideoAnalysis, notes: list[Note]) -> list[EvidenceDocument]:
    docs = [
        EvidenceDocument(
            id=digest(job.id, n.track, n.start, n.end, n.text)[:16],
            owner=job.id,
            kind=n.track,
            text=n.text,
            start=n.start,
            end=n.end,
            approximate=n.approximate,
        )
        for n in notes
    ]
    return list({d.id: d for d in docs}.values())


async def process_video(repo: CollectionRepo, job: VideoAnalysis):
    asset = await repo.require(MediaAsset, job.asset_id)
    issues = []

    async def publish_speech(notes: list[Note]):
        # A first import is readable while slower visual processing is underway.
        # During a retry readers keep the last published complete revision.
        if job.revision == 0:
            async with repository() as progress:
                await progress.replace_docs(job.id, evidence_documents(job, notes))

    with TemporaryDirectory() as directory:
        path = Path(directory) / "source"
        await asyncio.to_thread(
            storage().get_to_file,
            StoredObjectRef(
                bucket=settings.MINIO_BUCKET_NAME, object_name=asset.object_key
            ),
            str(path),
        )
        notes = await collect_notes(path, job, issues, publish_speech)
    docs = evidence_documents(job, notes)
    job.short, job.detail, job.citations = "", "", []
    if docs:
        try:
            report = await video_report(
                docs, f"标题 {job.title}。覆盖 {job.reason} {issues}\n"
            )
            job.short, job.detail, job.citations = (
                report.short,
                report.detail,
                report.citations,
            )
            for kind, value in [("short", report.short), ("detail", report.detail)]:
                for i in range(0, len(value), 1200):
                    docs.append(
                        EvidenceDocument(
                            id=digest(job.id, kind, i)[:16],
                            owner=job.id,
                            kind=kind,
                            text=value[i : i + 1200],
                        )
                    )
        except Exception as exc:
            issues.append("单片报告 " + error_label(exc))
        try:
            await vectors(docs)
        except Exception as exc:
            issues.append("索引 " + error_label(exc))
    await repo.replace_docs(job.id, docs)
    job.issues = issues
    coverage_only = {"没有音轨", "未检测到讲话"}
    has_visual = any(d.kind == "visual" for d in docs)
    incomplete = any(issue not in coverage_only or not has_visual for issue in issues)
    job.status = "partial" if incomplete or not docs else "ready"
    job.revision += 1
    for cid in await repo.affected(job.id):
        await repo.dirty(cid)
