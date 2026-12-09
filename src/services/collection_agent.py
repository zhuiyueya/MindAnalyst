"""Bounded model-selected tools. The server binds every tool to the current collection."""

import asyncio
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal
from pydantic import Field, model_validator

from src.adapters.sources.bilibili.collection_video import canonical_url
from src.adapters.storage.service import StoredObjectRef
from src.core.config import settings
from src.domain.collections import (
    Answer,
    AuthorLimit,
    DTO,
    Evidence,
    Interval,
    MemberInfo,
    inline_evidence_ids,
    Policy,
    Question,
    SourceInput,
)
from src.models.collections import MediaAsset
from src.repositories.collection_repo import digest, evidence, repository
from src.services import collection_service
from src.services.collection_analysis import (
    cached_window,
    collection_model,
    embedder,
    embedding_lock,
    error_label,
    observe,
    storage,
)
from src.services.collection_sources import queue_source, source_status


class Finish(DTO):
    tool: Literal["answer"]
    text: str
    citations: list[str] = Field(default_factory=list)


class Search(DTO):
    tool: Literal["search_evidence"]
    query: str = Field(min_length=1, max_length=300)
    asset_id: str | None = None
    author: str | None = None
    track: Literal["subtitle", "asr", "visual"] | None = None


class Passage(DTO):
    tool: Literal["read_passage"]
    evidence_id: str


class SpeechAt(DTO):
    """Read stored subtitles or ASR covering an instant in the named video."""

    tool: Literal["read_speech_at"]
    asset_id: str | None = Field(
        default=None, description="作品清单内的 ID，未指定时使用播放器"
    )
    seconds: float | None = Field(
        default=None,
        ge=0,
        description="用户指定的原片秒数，如 1:45 为 105；缺省使用播放器位置",
    )


class ReadReport(DTO):
    tool: Literal["read_report"]
    author_collection_id: str | None = None
    offset: int = Field(default=0, ge=0)
    asset_id: str | None = None


class Import(DTO):
    author_limit: AuthorLimit | None = None
    tool: Literal["import_source"]
    url: str | None = None
    uploaded_asset_id: str | None = None
    policy: Policy | None = None

    @model_validator(mode="after")
    def one_input(self):
        if bool(self.url) == bool(self.uploaded_asset_id):
            raise ValueError("请提供一个链接或已上传的视频引用")
        if self.uploaded_asset_id and self.author_limit is not None:
            raise ValueError("作品数量只适用于作者主页链接")
        return self


class Status(DTO):
    tool: Literal["get_import_status"]


class Inspect(DTO):
    tool: Literal["inspect_clip"]
    asset_id: str | None = None
    seconds: float | None = Field(default=None, ge=0)


class Decision(DTO):
    action: Annotated[
        Finish | Search | Passage | SpeechAt | ReadReport | Import | Status | Inspect,
        Field(discriminator="tool"),
    ]


class VideoDecision(DTO):
    action: Annotated[
        Finish | Search | Passage | SpeechAt | ReadReport | Inspect,
        Field(discriminator="tool"),
    ]


async def search(cid: str, tool: Search) -> tuple[list[str], list[Evidence]]:
    async with embedding_lock:
        vec = await asyncio.to_thread(embedder().embed_text, tool.query)
    async with repository() as repo:
        members = {m.job: m for m in await repo.members(cid, tool.asset_id)}
        hits = await repo.search(
            cid,
            tool.query,
            vec.values,
            vec.model,
            tool.asset_id,
            author=tool.author,
            track=tool.track,
        )
        text, refs = [], []
        for hit in hits:
            member = members.get(hit.owner)
            if hit.start is not None and member:
                refs.append(evidence(hit, member.asset_id))
                text.append(
                    f"{member.title} {member.author or '作者未知'} [{hit.id}] {hit.text}"
                )
            else:
                text.append(hit.kind + " " + hit.text)
        return text, refs


async def passage(cid: str, key: str, asset_id: str | None = None) -> list[Evidence]:
    async with repository() as repo:
        for member in await repo.members(cid, asset_id):
            docs = [d for d in await repo.docs(member.job) if d.start is not None]
            for i, doc in enumerate(docs):
                if doc.id == key:
                    return [
                        evidence(d, member.asset_id)
                        for d in docs[max(0, i - 1) : i + 2]
                    ]
    raise LookupError("资料集中找不到该段原文")


def requested_position(
    question: Question, action: SpeechAt | Inspect
) -> tuple[str, float]:
    playback = question.playback
    aid = action.asset_id or (playback.asset_id if playback else None)
    seconds = action.seconds
    if seconds is None and playback and playback.asset_id == aid:
        seconds = playback.seconds
    if aid is None or seconds is None:
        raise ValueError("需要视频名称及播放时间")
    return aid, seconds


def last_named_video(request: Question, members: list[MemberInfo]) -> str | None:
    """Recover a single identifiable subject, ignoring lists and collection-wide reports."""
    for turn in reversed(request.history):
        ids = set(inline_evidence_ids(turn.text))
        named = [m for m in members if m.asset_id in turn.text or m.title in turn.text]
        cited = [m for m in members if ids.intersection(m.citations)]
        matches = named or cited
        if len(matches) == 1:
            return matches[0].asset_id
    return members[0].asset_id if len(members) == 1 else None


def plain_speech_lookup(question: str) -> bool:
    return bool(
        re.search(
            r"(?:讲|说)(?:(?:的|了|的是|的是关于)\s*)*(?:什么|啥)|(?:原文|原话)是(?:什么|啥)",
            question,
        )
    )


def timestamp_request(request: Question, members: list[MemberInfo]) -> SpeechAt | None:
    # Resolve simple, deictic time lookups without letting the model guess another
    # collection member. Named subjects and analytical questions use the tool loop.
    q = request.question.strip(" ？?。")
    match = re.fullmatch(
        r"(?:这个视频|这部视频|这期视频|这期|这里|它)?\s*(?:在)?\s*"
        r"(\d{1,4})[:：]([0-5]\d)\s*(?:处|时|的时候|附近)?\s*(?:具体)?(?:讲|说)(?:了|的|的是)?(?:啥|什么)(?:内容)?",
        q,
    )
    if not match:
        return None
    aid = (
        request.playback.asset_id
        if request.playback
        else last_named_video(request, members)
    )
    return SpeechAt(
        tool="read_speech_at", asset_id=aid, seconds=60 * int(match[1]) + int(match[2])
    )


def speech_excerpt(refs: list[Evidence], title: str, seconds: float) -> Answer:
    def stamp(t: float) -> str:
        return f"{int(t) // 60}:{int(t) % 60:02d}"

    text = f"{title} 在 {stamp(seconds)} "
    if not refs:
        return Answer(
            text=text + "处没有覆盖该时刻的字幕或语音笔记。",
            citations=[],
            tools=["read_speech_at"],
        )
    parts = [
        f"{stamp(n.start)}–{stamp(n.end)}（{'近似转写' if n.approximate else '字幕'}）：“{n.text}”"
        for n in refs
    ]
    return Answer(
        text=text + "落在以下语音记录内。\n\n" + "\n\n".join(parts),
        citations=refs,
        tools=["read_speech_at"],
    )


async def read_speech_at(
    cid: str, question: Question, action: SpeechAt
) -> list[Evidence]:
    aid, seconds = requested_position(question, action)
    async with repository() as repo:
        asset = await repo.member_asset(cid, aid)
        if seconds >= asset.duration:
            raise ValueError("该时间已到达或超过视频末尾")
        return await repo.speech_at(cid, aid, seconds)


async def inspect(cid: str, question: Question, action: Inspect) -> list[Evidence]:
    aid, seconds = requested_position(question, action)
    async with repository() as repo:
        member = await repo.member(cid, aid)
        asset = await repo.require(MediaAsset, aid)
    if seconds > member.duration:
        raise ValueError("时间超出原片范围")
    half = settings.COLLECTION_CLIP_SECONDS / 2
    window = Interval(
        start=max(0, seconds - half), end=min(asset.duration, seconds + half)
    )
    key = digest(
        "inspect",
        cid,
        aid,
        window.model_dump(),
        question.question,
        collection_model().scene("visual", member.visual_model).model_dump(),
    )

    async def produce():
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "source"
            await asyncio.to_thread(
                storage().get_to_file,
                StoredObjectRef(
                    bucket=settings.MINIO_BUCKET_NAME, object_name=asset.object_key
                ),
                str(path),
            )
            return await observe(
                path, window, question.question, model_id=member.visual_model
            )

    notes = await cached_window(key, aid, produce, collection_id=cid)
    return [
        Evidence(**n.model_dump(), id=digest(key, i)[:16], asset_id=aid)
        for i, n in enumerate(notes)
    ]


async def answer(cid: str, request: Question, asset_id: str | None = None) -> Answer:
    if asset_id:
        async with repository() as repo:
            member = await repo.member(cid, asset_id)
        members = [member]
        name, kind, author = member.title, "视频", member.author
        report, report_status = None, member.status
    else:
        view = await collection_service.detail(cid)
        members = view.members
        name, kind, author = view.name, view.kind, view.author
        report, report_status = view.report, view.report_status
    point = timestamp_request(request, members)
    if point:
        if not point.asset_id:
            return Answer(
                text="你想看哪一部视频的这个时间点？可以告诉我片名或内容主题。",
                citations=[],
                tools=[],
            )
        member = next((m for m in members if m.asset_id == point.asset_id), None)
        if member is None:
            raise LookupError("资料集中没有这条视频")
        if point.seconds >= member.duration:
            return Answer(text="该时间已到达或超过视频末尾。", citations=[], tools=[])
        refs = await read_speech_at(cid, request, point)
        return speech_excerpt(refs, member.title, point.seconds)
    sources = [] if asset_id else await source_status(cid)
    included = {s.author_collection_id for s in sources if s.author_collection_id}
    request_urls = set()
    for raw in re.findall(r"https?://[^\s，。！？<>]+", request.question):
        try:
            request_urls.add(canonical_url(raw))
        except ValueError:
            pass
    context = json.dumps(
        {
            "资料集": name,
            "类型": kind,
            "目标作者": author,
            "资料集报告": report.detail[:6000] if report else "",
            "报告状态": report_status,
            "作品": [
                {
                    "asset_id": m.asset_id,
                    "文件": m.title,
                    "作者": m.author,
                    "分P": m.part,
                    "时长秒": m.duration,
                    "内容简述": m.short[:160],
                }
                for m in members
            ],
            "收录的作者资料集": sorted(included),
            "报告版本": report.version if report else None,
            "对话": request.model_dump(mode="json", include={"question", "history", "playback"}),
            "下一步的返回格式": VideoDecision.model_json_schema()
            if asset_id
            else Decision.model_json_schema(),
        },
        ensure_ascii=False,
    )
    seen: dict[str, Evidence] = {}
    trace, results = [], []
    clip_used = False
    for step in range(settings.COLLECTION_AGENT_STEPS):
        # Give the last turn to synthesis. Repeating tools consumes the same bounded budget.
        last = step == settings.COLLECTION_AGENT_STEPS - 1
        decision = await collection_model().generate(
            "agent",
            context
            + "\n"
            + "\n".join(results)
            + ("\n请立即使用 answer 回答。" if last else ""),
            VideoDecision if asset_id else Decision,
        )
        action = decision.action
        if asset_id and isinstance(action, (Search, SpeechAt, ReadReport, Inspect)):
            action = action.model_copy(update={"asset_id": asset_id})
        if isinstance(action, Finish):
            return Answer(
                text=action.text,
                citations=[
                    seen[i] for i in dict.fromkeys(action.citations) if i in seen
                ],
                tools=trace,
            )
        trace.append(action.tool)
        refs = []
        try:
            if isinstance(action, Search):
                text, refs = await search(cid, action)
                result = "\n".join(text)
            elif isinstance(action, SpeechAt):
                refs = await read_speech_at(cid, request, action)
                # For a simple point lookup, return the retrieved source directly;
                # another generation can mislabel an approximate hit as a missing record.
                last_questions = [t.text for t in request.history if t.role == "user"]
                clarification = re.fullmatch(
                    r"(?:是的?|对的?|没错|确认|就(?:是|讲|说).+)",
                    request.question.strip(" 。！？!?"),
                )
                if clarification and any(
                    plain_speech_lookup(q) for q in last_questions[-2:]
                ):
                    aid, seconds = requested_position(request, action)
                    member = next((m for m in members if m.asset_id == aid), None)
                    if member:
                        result_answer = speech_excerpt(refs, member.title, seconds)
                        result_answer.tools = trace
                        return result_answer
                result = "覆盖该时间的语音笔记" if refs else "该时间没有字幕或语音转写"
            elif isinstance(action, Passage):
                refs = await passage(cid, action.evidence_id, asset_id)
                result = "原片上下文"
            elif isinstance(action, ReadReport):
                scoped_report = report
                if action.author_collection_id and not asset_id:
                    if action.author_collection_id not in included:
                        raise LookupError("作者报告不属于当前资料集")
                    scoped_report = (
                        await collection_service.detail(action.author_collection_id)
                    ).report
                if action.asset_id:
                    v = await collection_service.video(cid, action.asset_id)
                    refs = [n for n in v.notes if n.id in v.citations]
                    result = v.detail
                else:
                    result = scoped_report.detail if scoped_report else "报告生成中"
                    if scoped_report:
                        for m in members:
                            keys = set(scoped_report.citations).intersection(
                                m.citations
                            )
                            if keys:
                                v = await collection_service.video(cid, m.asset_id)
                                refs.extend(n for n in v.notes if n.id in keys)
                result = result[action.offset : action.offset + 8000]
            elif isinstance(action, Status):
                result = json.dumps(
                    [(m.title, m.status, m.issues) for m in members],
                    ensure_ascii=False,
                )
                result += "\n" + "\n".join(
                    s.model_dump_json() for s in await source_status(cid)
                )
            elif isinstance(action, Import):
                if action.url:
                    if canonical_url(action.url) not in request_urls:
                        raise ValueError("只能导入用户在本条消息提供的链接")
                    receipt = await queue_source(
                        cid,
                        SourceInput(
                            url=action.url,
                            policy=action.policy,
                            author_limit=action.author_limit,
                        ),
                    )
                else:
                    # Resolve the reference through membership before allowing a retry.
                    member = next(
                        (
                            m
                            for m in members
                            if m.asset_id == action.uploaded_asset_id
                        ),
                        None,
                    )
                    if member is None or not (
                        member.title in request.question
                        or member.asset_id in request.question
                    ):
                        raise ValueError("请提供本资料集已上传文件的名称或编号")
                    receipt = await collection_service.retry(
                        cid, member.asset_id, action.policy
                    )
                result = receipt.model_dump_json()
            else:
                if clip_used:
                    raise ValueError("已使用本轮画面核验额度")
                clip_used = True
                refs = await inspect(cid, request, action)
                result = "局部画面核验"
            refs = refs[:15]
            seen.update((r.id, r) for r in refs)
            results.append(
                action.tool
                + " "
                + result[:8000]
                + "\n"
                + "\n".join(r.model_dump_json() for r in refs)
            )
        except Exception as exc:
            results.append(action.tool + " 工具失败 " + error_label(exc))
    return Answer(
        text="本轮工具调用已达到上限，未生成有依据的回答。", citations=[], tools=trace
    )
