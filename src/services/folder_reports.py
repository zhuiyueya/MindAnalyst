"""Reports are scoped to the visible library membership, including cross-collection moves."""

from src.domain.collections import (
    FolderCitation,
    FolderReport,
    FolderReportEdition,
    FolderReportMember,
)
from src.models.collections import EvidenceDocument, LibraryFolder
from src.repositories.collection_repo import digest, repository, window_repository
from src.services.collection_analysis import collection_model, verified
from src.services.collection_service import synthesize_report


def signature(folder: LibraryFolder, members: list[FolderReportMember]) -> str:
    return digest(
        folder.name,
        collection_model().scene("report").model_dump(),
        [m.model_dump() for m in members],
    )


def linked_citations(
    ids: list[str], documents: list[EvidenceDocument], members: list[FolderReportMember]
) -> list[FolderCitation]:
    by_id = {doc.id: doc for doc in documents}
    by_job = {m.job: m for m in reversed(members)}
    links = []
    for key in ids:
        doc = by_id.get(key)
        if doc is not None and doc.start is not None and doc.owner in by_job:
            member = by_job[doc.owner]
            links.append(
                FolderCitation(
                    id=key,
                    collection_id=member.collection_id,
                    asset_id=member.asset_id,
                    title=member.title,
                    seconds=doc.start,
                )
            )
    return links


async def folder_report(
    owner: str, fid: str, generate: bool = False, *, force: bool = False
) -> FolderReport:
    # Model usage is written on the main pool while synthesis holds its lock.
    transaction = (
        window_repository(digest("folder-report", fid)) if generate else repository()
    )
    async with transaction as repo:
        folder = await repo.require_folder(owner, fid)
        members = await repo.folder_report_members(owner, fid)
        eligible = [m for m in members if m.detail and m.citations]
        processing = any(m.status in ("running", "queued") for m in members)
        result = FolderReport(
            status="available",
            total=len(members),
            included=len(eligible),
            processing=processing,
        )
        if not members:
            result.status = "empty"
            return result
        if not eligible:
            result.status = "waiting" if processing else "unavailable"
        version = signature(folder, members)
        body, ids = "", []
        regenerate = generate and force and bool(eligible)
        if not regenerate and folder.report_signature == version:
            body, ids = folder.report_body or "", folder.report_citations or []
        elif not regenerate and eligible:
            existing = await repo.complete_folder_snapshot(folder, members)
            if existing:
                body, ids = existing.detail, existing.citations
        if not body and (not generate or not eligible):
            previous_body, previous_ids = (
                folder.report_body,
                folder.report_citations or [],
            )
            if not previous_body:
                legacy = await repo.legacy_folder_snapshot(folder)
                if legacy:
                    previous_body, previous_ids = legacy.detail, legacy.citations
            if previous_body:
                docs = await repo.cited_documents(
                    [m.job for m in members], set(previous_ids)
                )
                result.previous = FolderReportEdition(
                    detail=previous_body,
                    citations=linked_citations(previous_ids, docs, members),
                )
            return result

        eligible_jobs = {m.job: m for m in reversed(eligible)}
        documents = await repo.cited_documents(
            list(eligible_jobs),
            set(ids) | {key for m in eligible for key in m.citations},
        )
        by_id = {d.id: d for d in documents}
        if not body:
            lines = []
            for m in eligible_jobs.values():
                refs = "\n".join(
                    f"[{d.id}] {d.text}"
                    for key in m.citations
                    if (d := by_id.get(key)) and d.owner == m.job
                )
                lines.append(
                    f"{m.title} P{m.part} 作者 {m.author or '未知'}\n{m.detail}\n原片证据\n{refs}"
                )
            report = await synthesize_report(
                lines,
                f"主题 {folder.name}。已纳入 {len(eligible)}/{len(members)} 部视频。\n",
            )
            body, ids = (
                report.detail,
                verified(report.citations, documents, report.detail),
            )
            if (
                signature(folder, await repo.folder_report_members(owner, fid))
                != version
            ):
                raise ValueError("生成期间文件夹内容有更新，请重新查看报告")
            folder.report_signature, folder.report_body, folder.report_citations = (
                version,
                body,
                ids,
            )

        result.citations = linked_citations(ids, documents, eligible)
        result.status, result.detail = "ready", body
        return result
