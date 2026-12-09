from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import httpx
from src.adapters.sources.bilibili import collection_video as adapter


class PublicVideoTests(TestCase):
    def setUp(self):
        self.work = {
            "aid": 51,
            "bvid": "BV1234",
            "title": "作品",
            "state": 0,
            "pubdate": 100,
            "owner": {"name": "作者"},
            "rights": {"pay": 0, "ugc_pay": 0, "is_stein_gate": 0},
            "pages": [
                {"page": n, "cid": 100 + n, "part": f"第{n}段", "duration": 8}
                for n in (1, 2)
            ],
        }
        self.play = {
            "timelength": 8000,
            "durl": [{"url": "https://cdn.example.test/video.mp4", "length": 8000}],
        }
        self.link = "https://www.bilibili.com/video/"

    def resolve(self, suffix):
        def response(endpoint, **kwargs):
            data = (
                self.work
                if endpoint == adapter.settings.BILIBILI_VIEW_URL
                else self.play
            )
            return httpx.Response(
                200,
                request=httpx.Request("GET", endpoint),
                json={"code": 0, "data": data},
            )

        with patch.object(adapter.httpx, "get", side_effect=response):
            return adapter.public_parts(self.link + suffix)

    def test_verified_identity_and_multipart_selection(self):
        first, second = self.resolve("av51")
        self.assertEqual(self.resolve("BV1234?p=2"), [second])
        self.assertEqual((first.cid, second.cid), (101, 102))
        with self.assertRaises(ValueError):
            self.resolve("BV1234?p=3")
        with self.assertRaises(ValueError):
            self.resolve("BV9999")

    def test_unverified_and_restricted_sources_never_return_a_shared_identity(self):
        self.work["rights"]["pay"] = 1
        self.assertIsNone(self.resolve("av51"))
        del self.work["rights"]
        self.assertIsNone(self.resolve("av51"))

    def test_preview_and_truncated_manifests_do_not_unlock_cached_video(self):
        self.play["is_preview"] = True
        self.assertIsNone(self.resolve("av51?p=1"))
        self.play["is_preview"] = False
        self.play["durl"][0]["length"] = 3000
        self.assertIsNone(self.resolve("av51?p=1"))

    def test_download_rechecks_page_version(self):
        part = self.resolve("av51?p=1")[0]
        result = adapter.Download(
            path=Path("example.mkv"),
            title="作品",
            author=None,
            external_id="BV1234_p1",
            part=1,
        )
        with (
            patch.object(adapter, "download", return_value=[result]),
            patch.object(
                adapter,
                "public_parts",
                return_value=[part.model_copy(update={"cid": 999})],
            ),
        ):
            with self.assertRaisesRegex(ValueError, "复核"):
                adapter.download_public(part, Path("."))
