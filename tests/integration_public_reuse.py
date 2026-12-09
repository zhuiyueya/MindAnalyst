"""Run against a disposable migrated DB and MinIO bucket with MIND_REUSE_TEST=1."""

import asyncio
import os
import logging
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4
from pathlib import Path
import time
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from sqlmodel import select

from src.adapters.sources.bilibili.collection_video import PublicPart
from src.api.main import app
from src.core.config import settings
from src.domain.collections import CollectionInput, SourceInput, VideoReport
from src.models.collections import MediaAsset, SourceImport, VideoAnalysis, MediaWindow
from src.repositories import account_repo
from src.repositories.collection_repo import digest, repository, window_engine
from src.database.db import engine
from src.services import (
    collection_analysis,
    collection_service,
    collection_sources,
    library_lifecycle,
)
from src.services.accounts import token_id


@unittest.skipUnless(
    os.getenv("MIND_REUSE_TEST") == "1", "requires disposable PostgreSQL and MinIO"
)
class SharedVideoIntegration(unittest.IsolatedAsyncioTestCase):
    async def asyncTearDown(self):
        await window_engine.dispose()
        await engine.dispose()

    async def test_concurrent_import_policy_version_privacy_and_deletion(self):
        logging.getLogger("httpx").setLevel(logging.WARNING)
        sample = (
            Path(__file__).resolve().parents[1] / "frontend/public/sample/shutter.mp4"
        )
        tmp = self.enterContext(TemporaryDirectory())
        script = Path(tmp) / "captions.srt"
        script.write_text("1\n00:00:00,000 --> 00:00:12,000\n测试片内字幕。\n")
        clip = Path(tmp) / "sample.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(sample),
                "-i",
                str(script),
                "-map",
                "0:v",
                "-map",
                "1:s",
                "-c:v",
                "copy",
                "-c:s",
                "mov_text",
                str(clip),
            ],
            check=True,
        )
        part = PublicPart(
            bvid="BV1234",
            cid=701,
            page=1,
            duration=12,
            published=100,
            title="公开样片",
            author="作者",
            subtitles=(),
        )
        tokens = [uuid4().hex, uuid4().hex]
        a, b = [
            await account_repo.login(
                f"{t}@example.test", token_id(t), int(time.time()) + 900, False
            )
            for t in tokens
        ]
        col_a, col_b = [
            await collection_service.create(CollectionInput(name="样本"), u.id, None)
            for u in (a, b)
        ]
        source = SourceInput(url=part.url, policy="off")
        tickets = [
            await collection_sources.queue_source(c.id, source) for c in (col_a, col_b)
        ]

        async def process(key):
            async with repository() as repo:
                job = await repo.require(SourceImport, key)
                await collection_sources.process_source(repo, job)
                self.assertEqual(job.status, "ready", job.message)

        def download(item, directory):
            time.sleep(
                0.12
            )  # Force the second transaction to contend for the same asset.
            return clip

        with (
            patch.object(
                collection_sources, "public_parts", return_value=[part]
            ) as resolve,
            patch.object(
                collection_service, "download_public", side_effect=download
            ) as downloads,
        ):
            await asyncio.wait_for(
                asyncio.gather(*(process(t.job) for t in tickets)), timeout=30
            )
            lhs, rhs = [
                (await collection_service.detail(c.id)).members[0]
                for c in (col_a, col_b)
            ]
            self.assertEqual((lhs.asset_id, lhs.job), (rhs.asset_id, rhs.job))
            self.assertEqual(downloads.call_count, 1)

            async with repository() as repo:
                job = await repo.claim(VideoAnalysis, VideoAnalysis.status, ("queued",))
                self.assertEqual(job.id, lhs.job)
                async with repository() as competing:
                    self.assertIsNone(
                        await competing.claim(
                            VideoAnalysis, VideoAnalysis.status, ("queued",)
                        )
                    )

                async def report(docs, context):
                    self.assertEqual([d.text for d in docs], ["测试片内字幕。"])
                    return VideoReport(
                        short="简介", detail="详述", citations=[docs[0].id]
                    )

                with (
                    patch.object(
                        collection_analysis, "video_report", side_effect=report
                    ) as generate_report,
                    patch.object(collection_analysis, "vectors", AsyncMock()),
                ):
                    await collection_analysis.process_video(repo, job)
                    generate_report.assert_awaited_once()
                self.assertEqual(job.status, "ready", job.issues)
            for col in (col_a, col_b):
                shared = await collection_service.video(col.id, lhs.asset_id)
                self.assertEqual(
                    (shared.short, shared.notes[0].text), ("简介", "测试片内字幕。")
                )
            different = await collection_service.retry(col_b.id, rhs.asset_id, "on")
            self.assertEqual(different.asset_id, lhs.asset_id)
            self.assertNotEqual(different.job, lhs.job)

            async def generate():
                await asyncio.sleep(0.1)
                return []

            producer = AsyncMock(side_effect=generate)
            key = digest(lhs.asset_id, "speech")
            await asyncio.gather(
                *(
                    collection_analysis.cached_window(key, lhs.asset_id, producer)
                    for _ in range(2)
                )
            )
            producer.assert_awaited_once()
            await collection_analysis.cached_window(
                digest(col_a.id, key), lhs.asset_id, producer, col_a.id
            )

            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://local",
                cookies={"ma_session": tokens[1]},
            ) as client:
                self.assertEqual(
                    (
                        await client.get(
                            f"/api/v1/collections/{col_a.id}/videos/{lhs.asset_id}"
                        )
                    ).status_code,
                    404,
                )
                self.assertEqual(
                    (
                        await client.get(
                            f"/api/v1/collections/{col_b.id}/videos/{lhs.asset_id}"
                        )
                    ).status_code,
                    200,
                )

            uploads = [
                await collection_service.attach_file(
                    c.id, clip, part.title, None, "off", upload=True
                )
                for c in (col_a, col_b)
            ]
            self.assertEqual(len({lhs.asset_id, *(u.asset_id for u in uploads)}), 3)
            async with repository() as repo:
                for job in await repo.db.scalars(select(VideoAnalysis)):
                    job.status = "ready"

            await library_lifecycle.erase(a.id, col_a.id)
            await library_lifecycle.clean_objects()
            view = await collection_service.video(col_b.id, rhs.asset_id)
            async with httpx.AsyncClient() as client:
                self.assertEqual(
                    (await client.get(view.playback)).content, clip.read_bytes()
                )
            async with repository() as repo:
                self.assertIsNone(await repo.find(MediaWindow, digest(col_a.id, key)))
                self.assertIsNotNone(await repo.find(MediaWindow, key))
                self.assertIsNone(await repo.find(MediaAsset, uploads[0].asset_id))

            resolve.return_value = [part.model_copy(update={"cid": 702})]
            await collection_sources.queue_source(col_b.id, source, refresh=True)
            await process(tickets[1].job)
            members = (await collection_service.detail(col_b.id)).members
            new_asset = next(m.asset_id for m in members if not m.direct)
            self.assertEqual(len(members), 2)
            self.assertNotEqual(new_asset, rhs.asset_id)
            self.assertEqual(downloads.call_count, 2)
            await library_lifecycle.clean_objects()
            async with repository() as repo:
                self.assertIsNone(await repo.find(MediaAsset, rhs.asset_id))
                for job in await repo.db.scalars(select(VideoAnalysis)):
                    job.status = "ready"
            await library_lifecycle.erase(b.id, col_b.id)
            await library_lifecycle.clean_objects()
            async with repository() as repo:
                self.assertIsNone(await repo.db.scalar(select(MediaAsset.id)))
            reopened = await collection_service.create(
                CollectionInput(name="重新导入"), b.id, None
            )
            ticket = await collection_sources.queue_source(reopened.id, source)
            downloads.side_effect = ValueError("模拟中断")
            async with repository() as repo:
                job = await repo.require(SourceImport, ticket.job)
                await collection_sources.process_source(repo, job)
                self.assertEqual(job.status, "partial")
                self.assertIsNone(await repo.db.scalar(select(MediaAsset.id)))
            downloads.side_effect = download
            await collection_sources.queue_source(reopened.id, source)
            await process(ticket.job)
            again = (await collection_service.detail(reopened.id)).members[0]
            self.assertEqual(again.asset_id, new_asset)
            async with repository() as repo:
                (await repo.require(VideoAnalysis, again.job)).status = "ready"
            await library_lifecycle.erase(b.id, reopened.id)
            await library_lifecycle.clean_objects()

    async def test_author_import_and_explicit_page_share_media(self):
        from src.adapters.sources.bilibili.types import (
            AuthorProfile,
            AuthorVideosResult,
            VideoItem,
        )
        from src.models.collections import Collection

        clip = (
            Path(__file__).resolve().parents[1] / "frontend/public/sample/shutter.mp4"
        )
        tokens = [uuid4().hex, uuid4().hex]
        users = [
            await account_repo.login(
                f"{t}@example.test", token_id(t), int(time.time()) + 900, False
            )
            for t in tokens
        ]
        parent, single = [
            await collection_service.create(
                CollectionInput(name="作者测试"), u.id, None
            )
            for u in users
        ]
        work = "https://www.bilibili.com/video/BV5678"
        home = "https://space.bilibili.com/12345"
        pages = [
            PublicPart(
                bvid="BV5678",
                cid=800 + i,
                page=i,
                duration=12,
                published=101,
                title=f"片段{i}",
                author="作者",
                subtitles=(),
            )
            for i in (1, 2)
        ]
        author = AuthorVideosResult(
            author=AuthorProfile(external_id="12345", name="作者"),
            source="bilix_api",
            videos=[VideoItem(bvid="BV5678", title="合辑", url=work)],
        )
        jobs = [
            await collection_sources.queue_source(
                c.id, SourceInput(url=link, policy="off")
            )
            for c, link in ((parent, home), (single, work + "?p=2"))
        ]
        with (
            patch.object(
                collection_sources.BilibiliSourceService,
                "fetch_author_and_videos",
                AsyncMock(return_value=author),
            ),
            patch.object(
                collection_sources,
                "public_parts",
                side_effect=lambda url: pages if url == work else pages[1:],
            ),
            patch.object(
                collection_service, "download_public", return_value=clip
            ) as downloads,
        ):
            for ticket in jobs:
                async with repository() as repo:
                    row = await repo.require(SourceImport, ticket.job)
                    await collection_sources.process_source(repo, row)
                    self.assertEqual(row.status, "ready", row.message)
            self.assertEqual(downloads.call_count, 2)
        async with repository() as repo:
            source = await repo.require(SourceImport, jobs[0].job)
            mirror_id = source.author_collection_id
            self.assertTrue((await repo.require(Collection, mirror_id)).hidden)
            materials = await repo.members(parent.id)
            self.assertEqual(
                {m.asset_id for m in materials},
                {m.asset_id for m in await repo.members(mirror_id)},
            )
            self.assertEqual(
                (await repo.members(single.id))[0].job,
                next(m.job for m in materials if m.part == 2),
            )
            for m in materials:
                (await repo.require(VideoAnalysis, m.job)).status = "ready"
        await collection_sources.remove_source(parent.id, jobs[0].job)
        await library_lifecycle.clean_objects()
        async with repository() as repo:
            self.assertIsNone(await repo.find(Collection, mirror_id))
            self.assertEqual(await repo.members(parent.id), [])
            self.assertEqual(len(await repo.members(single.id)), 1)
        for owner, collection in zip(users, (parent, single)):
            await library_lifecycle.erase(owner.id, collection.id)
        await library_lifecycle.clean_objects()
