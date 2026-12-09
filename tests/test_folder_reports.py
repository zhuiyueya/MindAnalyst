from contextlib import asynccontextmanager
import unittest
from unittest.mock import AsyncMock, patch

from src.domain.collections import FolderReportMember, ReportText
from src.models.collections import EvidenceDocument, LibraryFolder
from src.repositories.collection_repo import CollectionRepo
from src.services import folder_reports


class FolderReportsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = LibraryFolder(owner_id="owner", name="学习")
        self.members = [
            FolderReportMember(
                collection_id=cid,
                asset_id=cid,
                job=cid,
                title=cid,
                part=1,
                author=None,
                status="ready",
                revision=1,
                detail=f"笔记{cid}",
                citations=[cid],
            )
            for cid in ("source-a", "source-b")
        ]
        repo = AsyncMock(spec=CollectionRepo)
        repo.require_folder.return_value = self.folder
        repo.folder_report_members.side_effect = lambda *_: self.members.copy()
        self.repo = repo
        repo.legacy_folder_snapshot.return_value = None
        repo.complete_folder_snapshot.return_value = None
        repo.cited_documents.side_effect = lambda jobs, _: [
            EvidenceDocument(id=job, owner=job, kind="subtitle", text=job, start=i)
            for i, job in enumerate(jobs)
        ]

        @asynccontextmanager
        async def transaction(*_):
            yield repo

        for name in ("repository", "window_repository"):
            self.enterContext(patch.object(folder_reports, name, transaction))
        self.generate = self.enterContext(
            patch.object(folder_reports, "synthesize_report")
        )
        self.generate.return_value = ReportText(
            detail="两条笔记", citations=["source-b"]
        )

    async def report(self, generate=False):
        return await folder_reports.folder_report("owner", self.folder.id, generate)

    async def test_moving_a_video_invalidates_report_and_citations(self):
        result = await self.report(True)
        self.assertEqual(result.included, 2)
        self.assertEqual(result.citations[0].collection_id, "source-b")
        self.assertEqual((await self.report(True)).detail, "两条笔记")
        self.generate.assert_awaited_once()
        self.members.pop()
        result = await self.report()
        self.assertEqual(
            (result.status, result.included, result.detail), ("available", 1, "")
        )
        self.assertEqual(result.previous.detail, "两条笔记")
        self.assertEqual(result.previous.citations, [])
        self.generate.return_value = ReportText(
            detail="单条笔记", citations=["source-a"]
        )
        result = await self.report(True)
        lines, _ = self.generate.await_args.args
        self.assertNotIn("source-b", "".join(lines))
        self.assertEqual([c.asset_id for c in result.citations], ["source-a"])

    async def test_force_replaces_current_report_only_after_success(self):
        first = await self.report(True)
        self.generate.side_effect = ValueError("模型暂不可用")
        with self.assertRaises(ValueError):
            await folder_reports.folder_report(
                "owner", self.folder.id, generate=True, force=True
            )
        self.assertEqual((await self.report()).detail, first.detail)
        self.generate.side_effect = None
        self.generate.return_value = ReportText(
            detail="重新整理的笔记", citations=["source-a"]
        )
        new = await folder_reports.folder_report(
            "owner", self.folder.id, generate=True, force=True
        )
        self.assertEqual(new.detail, "重新整理的笔记")
        self.assertEqual((await self.report(True)), new)
        self.assertEqual(self.generate.await_count, 3)

    async def test_moved_video_keeps_legacy_report_until_replacement(self):
        self.repo.legacy_folder_snapshot.return_value = ReportText(
            detail="迁移前的报告", citations=["source-a"]
        )
        before = await self.report()
        self.assertEqual(before.previous.detail, "迁移前的报告")
        self.assertEqual(before.previous.citations[0].asset_id, "source-a")
        self.generate.side_effect = ValueError("模型暂不可用")
        with self.assertRaises(ValueError):
            await self.report(True)
        self.assertEqual((await self.report()).previous, before.previous)
        for member in self.members:
            member.detail = ""
            member.status = "running"
        waiting = await self.report()
        self.assertEqual(waiting.status, "waiting")
        self.assertEqual(waiting.previous, before.previous)

    async def test_membership_change_during_generation_is_not_published(self):
        async def move_during_generation(*_):
            self.members.pop()
            return ReportText(detail="旧结果", citations=["source-a"])

        self.generate.side_effect = move_during_generation
        with self.assertRaisesRegex(ValueError, "文件夹内容有更新"):
            await self.report(True)
        self.assertIsNone(self.folder.report_signature)
