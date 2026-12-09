from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, Mock, patch

from pydantic import ValidationError

from src.adapters.sources.bilibili.bilix import BilixCrawler
from src.adapters.sources.bilibili.collection_video import canonical_url, Download
from src.adapters.sources.bilibili.types import (
    AuthorProfile,
    AuthorVideosResult,
    VideoItem,
)
from src.core.config import settings
from src.domain.collections import SourceInput
from src.models.collections import Collection, SourceImport
from src.services import collection_sources as sources


class SourceLimitTests(unittest.IsolatedAsyncioTestCase):
    async def test_queue_default_all_and_retry(self):
        rows = {}
        collection = Collection(id="c", name="c", kind="topic")

        async def insert(row):
            rows.setdefault(row.id, row)

        async def require(model, key):
            return collection if model is Collection else rows[key]

        repo = Mock(insert_once=insert, require=require)

        @asynccontextmanager
        async def repository():
            yield repo

        home = "https://space.bilibili.com/123/upload/video"
        with patch.object(sources, "repository", repository):
            default = await sources.queue_source("c", SourceInput(url=home))
            self.assertEqual(
                default.author_limit, settings.BILIBILI_AUTHOR_IMPORT_LIMIT
            )
            few = await sources.queue_source("c", SourceInput(url=home, author_limit=3))
            rows[few.job].status = "ready"
            renewed = await sources.queue_source(
                "c", SourceInput(url=home, author_limit=3), refresh=True
            )
            self.assertEqual((renewed.job, renewed.status), (few.job, "queued"))
            unlimited = await sources.queue_source(
                "c", SourceInput(url=home, author_limit=0)
            )
            legacy = await sources.queue_source(
                "c", SourceInput(url=home), refresh=True
            )
            self.assertEqual(len({default.job, few.job, unlimited.job}), 3)
            self.assertEqual(unlimited.job, legacy.job)
            video = "https://www.bilibili.com/video/BV12345?p=2"
            self.assertIsNone(
                (await sources.queue_source("c", SourceInput(url=video))).author_limit
            )
            with self.assertRaises(ValueError):
                await sources.queue_source("c", SourceInput(url=video, author_limit=1))
        for invalid in [-1, 1.1, True]:
            with self.assertRaises(ValidationError):
                SourceInput(url=home, author_limit=invalid)
        self.assertEqual(canonical_url(home), "https://space.bilibili.com/123")

    async def test_worker_caps_unique_works_before_download_and_keeps_parts(self):
        author = AuthorProfile(external_id="123", name="样本")
        items = [
            VideoItem(bvid=key, title=key, url="https://www.bilibili.com/video/" + key)
            for key in ["BV1234", "BV1234", "BV5678", "BV9012"]
        ]
        discovery = AsyncMock(
            return_value=AuthorVideosResult(
                author=author, videos=items, source="browser"
            )
        )

        def download(url, directory):
            return [
                Download(
                    path=directory / str(part),
                    title=url,
                    author="样本",
                    external_id=url,
                    part=part,
                )
                for part in [1, 2]
            ]

        repo = AsyncMock()
        repo.require.return_value = Collection(
            id="c", name="样本", kind="author", author="123"
        )
        job = SourceImport(
            id="job",
            collection_id="c",
            url="https://space.bilibili.com/123",
            policy="off",
            author_limit=2,
        )
        with (
            patch.object(sources, "BilibiliSourceService") as adapter,
            patch.object(sources, "public_parts", return_value=None),
            patch.object(sources, "download", side_effect=download) as downloads,
            patch.object(sources, "attach_file", AsyncMock()) as attach,
        ):
            adapter.return_value.fetch_author_and_videos = discovery
            await sources.process_source(repo, job)
        discovery.assert_awaited_once_with(job.url, limit=2)
        self.assertEqual(
            [call.args[0] for call in downloads.call_args_list],
            [items[0].url, items[2].url],
        )
        self.assertEqual(attach.await_count, 4)
        self.assertEqual(job.status, "ready")

    async def test_bilix_tuple_pagination(self):
        first = ["BV" + str(i) for i in range(30)]
        with TemporaryDirectory() as tmp:
            crawler = BilixCrawler(str(Path(tmp)))
            for limit, calls, count in [(2, 1, 2), (31, 2, 31), (0, 2, 32)]:
                with patch(
                    "src.adapters.sources.bilibili.bilix.api.get_up_video_info",
                    AsyncMock(
                        side_effect=[
                            ("作者", 32, first),
                            ("作者", 32, ["BV30", "BV31"]),
                        ]
                    ),
                ) as api:
                    rows = await crawler.get_videos("123", limit)
                self.assertEqual(len(rows), count)
                self.assertEqual(rows[0].bvid, "BV0")
                self.assertEqual(api.await_count, calls)
