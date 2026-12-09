"""Answer from the current folder membership and its verified source passages."""

import asyncio
import json
import logging

from src.adapters.embedding.types import EmbeddingAdapterError
from pydantic import Field
from src.core.config import settings
from src.domain.collections import Answer, DTO, Question, inline_evidence_ids
from src.repositories.collection_repo import evidence, repository
from src.services.collection_analysis import collection_model, embedder, embedding_lock
from src.services.folder_reports import folder_report

log = logging.getLogger(__name__)


class FolderReply(DTO):
    text: str = Field(min_length=1)
    citations: list[str]


async def answer(owner: str, fid: str, question: Question) -> Answer:
    report = await folder_report(owner, fid)
    async with repository() as repo:
        folder = await repo.require_folder(owner, fid)
        members = await repo.folder_report_members(owner, fid)
    jobs = {m.job: m for m in members}
    if not jobs:
        return Answer(
            text="这个文件夹里还没有视频。添加视频后，可以在这里继续聊。",
            citations=[],
            tools=[],
        )
    vector = None
    try:
        async with embedding_lock:
            vector = await asyncio.to_thread(embedder().embed_text, question.question)
    except EmbeddingAdapterError:
        log.warning(
            "Folder chat is using keyword and report evidence without embeddings"
        )
    async with repository() as repo:
        hits = await repo.folder_passages(
            list(jobs),
            question.question,
            vector.values if vector else None,
            vector.model if vector else None,
        )
        # Include representative timed sources even when an index is still being built.
        refs = await repo.cited_documents(
            list(jobs), {key for m in jobs.values() for key in m.citations[:2]}
        )
    budget = settings.COLLECTION_REPORT_CHARS
    passages = {}
    for doc in [*hits, *refs]:
        if doc.id in passages:
            continue
        m = jobs[doc.owner]
        ref = evidence(doc, m.asset_id)
        ref.collection_id = m.collection_id
        if len(ref.text) > budget:
            continue
        passages[ref.id] = ref
        budget -= len(ref.text)
        if budget <= 0:
            break
    context = {
        "文件夹": folder.name,
        "综合报告": report.detail[: settings.COLLECTION_REPORT_CHARS],
        "视频": [
            {
                "标题": m.title,
                "作者": m.author,
                "视频编号": m.asset_id,
                "笔记": m.detail[
                    : max(0, min(2000, settings.COLLECTION_REPORT_CHARS // len(jobs)))
                ],
            }
            for m in jobs.values()
        ],
        "证据": [p.model_dump() for p in passages.values()],
        "对话": [t.model_dump() for t in question.history],
        "问题": question.question,
    }
    reply = await collection_model().generate(
        "folder_chat", json.dumps(context, ensure_ascii=False), FolderReply
    )
    ids = dict.fromkeys([*reply.citations, *inline_evidence_ids(reply.text)])
    return Answer(
        text=reply.text,
        citations=[passages[i] for i in ids if i in passages],
        tools=["search_evidence"],
    )
