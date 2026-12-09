"""Public routes must stay available while all private paths require a session."""

import unittest
from uuid import uuid4
from fastapi.testclient import TestClient
from pydantic import ValidationError
from src.api.main import app
from src.domain.account import BatchStart
from src.domain.collections import CollectionInput


class PrivateWorkspaceTests(unittest.TestCase):
    def test_private_routes_and_public_entry(self):
        client = TestClient(app)
        self.assertEqual(client.get("/api/v1/public/import-options").status_code, 200)
        self.assertIsNone(client.get("/api/v1/account/me").json())
        for path in [
            "collections",
            "collections/x",
            "collections/folders",
            "collections/library-videos",
            "collections/x/videos/y",
            "collections/x/videos/y/preview.jpg",
            "collections/x/chat",
            "collections/x/reports",
            "ops/tasks",
            "llm_calls",
            "account/feedback",
        ]:
            with self.subTest(path=path):
                self.assertEqual(client.get("/api/v1/" + path).status_code, 401)

    def test_foreign_origin_cannot_write(self):
        client = TestClient(app)
        result = client.post(
            "/api/v1/account/code",
            headers={"Origin": "https://elsewhere.example", "X-Mind-Request": "1"},
            json={"email": "reader@example.test"},
        )
        self.assertEqual(result.status_code, 403)

    def test_batch_requires_a_single_destination_and_material(self):
        valid = BatchStart(
            key=uuid4(),
            new_collection=CollectionInput(kind="topic", name="样例"),
            filenames=["one.mp4"],
            sources=[],
        )
        with self.assertRaises(ValidationError):
            BatchStart.model_validate({**valid.model_dump(), "target": "another"})
        with self.assertRaises(ValidationError):
            BatchStart.model_validate({**valid.model_dump(), "filenames": []})

    def test_default_import_requires_no_folder_or_named_analysis(self):
        from src.services.import_batches import default_analysis

        base = {"key": uuid4(), "sources": [], "filenames": ["一条.mp4"]}
        free = BatchStart.model_validate(base)
        self.assertIsNone(free.folder_id)
        self.assertTrue(default_analysis(free).single_video)
        self.assertEqual(default_analysis(free).name, "一条.mp4")
        author = BatchStart.model_validate(
            {
                **base,
                "sources": [{"url": "https://space.bilibili.com/123"}],
                "filenames": [],
            }
        )
        self.assertEqual(default_analysis(author).author, "123")
        with self.assertRaises(ValidationError):
            BatchStart.model_validate(
                {**base, "target": "existing", "folder_id": "other"}
            )


class RecentActivityTests(unittest.IsolatedAsyncioTestCase):
    async def test_saved_position_and_unchanged_folder_preserve_recency(self):
        from unittest.mock import AsyncMock, Mock
        from src.domain.collections import Playback
        from src.models.collections import CollectionMember
        from src.repositories.collection_repo import CollectionRepo

        member = CollectionMember(collection_id="c", asset_id="v", activity=8)
        repo = CollectionRepo(AsyncMock())
        repo.lock_collection = AsyncMock()
        repo.member_asset = AsyncMock(return_value=Mock(id="v", duration=12))
        repo.library_member = AsyncMock(return_value=member)

        await repo.remember("c", Playback(asset_id="v", seconds=4))
        await repo.move_video("c", "v", None)
        self.assertEqual((member.resume_second, member.activity), (4, 8))
        await repo.move_video("c", "v", "folder")
        self.assertGreater(member.activity, 8)
