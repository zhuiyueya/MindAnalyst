"""Exercise the running application with real video files and configured model providers."""

import argparse
import os
import re
import time
from collections import Counter
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright


def poll(client: httpx.Client, cid: str, timeout: float):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(f"/{cid}")
        response.raise_for_status()
        collection = response.json()
        if all(
            m["status"] in {"ready", "partial", "failed"} for m in collection["members"]
        ):
            if collection["report_status"] == "ready":
                return collection
            if collection["report_status"].startswith("failed") or not any(
                m["detail"] for m in collection["members"]
            ):
                raise RuntimeError(f"Report unavailable: {collection['report_status']}")
        time.sleep(3)
    raise TimeoutError("Collection has not finished within the configured timeout")


def verify(args):
    root = args.url.rstrip("/")
    token = os.environ.get("MIND_TEST_SESSION")
    if not token:
        raise SystemExit("请在 MIND_TEST_SESSION 环境变量中配置测试账号的有效会话")
    with (
        httpx.Client(
            cookies={"ma_session": token},
            headers={"X-Mind-Request": "1"},
            base_url=root + "/api/v1/collections",
            follow_redirects=True,
            timeout=180,
        ) as api,
        sync_playwright() as pw,
    ):
        browser = pw.chromium.launch(channel=args.browser_channel, headless=True)
        page = browser.new_page()
        page.context.add_cookies([{"name": "ma_session", "value": token, "url": root}])
        if args.collection:
            cid = args.collection
        else:
            page.goto(root + "/ingest")
            page.locator(".preferences summary").click()
            page.get_by_label("名称（可选）").fill("视频上传验收")
            page.locator("input[type=file]").set_input_files(
                [str(p.resolve()) for p in args.files]
            )
            if args.visual_model:
                page.get_by_label("上传使用的视觉模型").select_option(args.visual_model)
            page.locator(".composer .primary-button").click()
            page.wait_for_url("**/collections/*", timeout=180000)
            cid = page.url.rsplit("/", 1)[-1].split("?")[0]
            page.wait_for_function(
                "n => document.querySelectorAll('.video-card').length === n || (n === 1 && document.querySelector('video'))",
                arg=len(args.files),
                timeout=180000,
            )
        collection = poll(api, cid, args.timeout)
        page.goto(root + "/collections/" + cid)
        all_notes = {}
        for m in collection["members"]:
            response = api.get(f"/{cid}/videos/{m['asset_id']}")
            response.raise_for_status()
            video = response.json()
            with httpx.stream(
                "GET", video["playback"], headers={"Range": "bytes=0-63"}
            ) as media:
                assert media.status_code == 206 and len(media.read()) == 64
            notes = video["notes"]
            counts = Counter(n["track"] for n in notes)
            assert all(
                0 <= n["start"] < n["end"] <= m["duration"] + 0.05 for n in notes
            )
            assert set(m["citations"]).issubset(n["id"] for n in notes)
            all_notes.update((n["id"], n) for n in notes)
            if notes:
                assert video["short"] and video["detail"], (
                    f"Missing report for {m['title']}"
                )
                if not collection["single_video"]:
                    page.get_by_role(
                        "link", name="阅读 " + m["title"], exact=True
                    ).click()
                page.get_by_role(
                    "heading", name=f"{m['title']} · P{m['part']}", exact=True
                ).wait_for()
                index = next((i for i, n in enumerate(notes) if n["start"] > 0), 0)
                page.locator(".timeline button").nth(index).click()
                page.wait_for_function(
                    "s=>Math.abs(document.querySelector('video').currentTime-s)<.25",
                    arg=notes[index]["start"],
                )
                if not collection["single_video"]:
                    page.get_by_role("link", name="‹ 全部视频", exact=True).click()
            print(m["title"], m["status"], dict(counts), m["issues"], flush=True)
        report = collection["report"]
        assert report["citations"] and set(report["citations"]) <= all_notes.keys()
        assert report["detail"]
        inline = set(
            re.findall(r"(?<![0-9a-f])[0-9a-f]{16}(?![0-9a-f])", report["detail"])
        )
        assert inline <= set(report["citations"]), "Unresolved reference in report text"
        key = report["citations"][0]
        ref = all_notes[key]
        member = next(
            m for m in collection["members"] if m["asset_id"] == ref["asset_id"]
        )
        page.get_by_role("navigation", name="资料集视图").get_by_role(
            "link",
            name="综合报告"
            if collection["single_video"]
            else "作者报告"
            if collection["kind"] == "author"
            else "主题报告",
        ).click()
        page.locator(f".reading [data-ref='{key}']").first.click()
        page.get_by_role(
            "heading", name=f"{member['title']} · P{member['part']}", exact=True
        ).wait_for()
        page.wait_for_function(
            "s=>Math.abs(document.querySelector('video').currentTime-s)<.25",
            arg=ref["start"],
        )
        q = (
            args.question
            or "请查原片笔记，解释资料集中一个具体观点，给出可以跳转的引用。"
        )
        page.get_by_role("link", name="问答 Agent", exact=True).click()
        page.get_by_placeholder("提问或发送 B 站链接").fill(q)
        with page.expect_response(
            lambda r: r.url.endswith(f"/{cid}/chat"), timeout=240000
        ) as response:
            page.get_by_role("button", name="发送", exact=True).click()
        assert response.value.ok
        reply = response.value.json()
        assert reply["tools"] and reply["citations"]
        for citation in reply["citations"]:
            original = all_notes[citation["id"]]
            assert (
                citation["asset_id"] == original["asset_id"]
                and citation["start"] == original["start"]
            )
        print(
            report["coverage"],
            reply["tools"],
            len(reply["citations"]),
            root + "/collections/" + cid,
        )
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument(
        "--collection", help="Verify an existing collection without uploading again"
    )
    parser.add_argument("--url", default="http://127.0.0.1:5173")
    parser.add_argument("--browser-channel", default="chrome")
    parser.add_argument("--timeout", type=float, default=2400)
    parser.add_argument("--question")
    parser.add_argument(
        "--visual-model", help="Explicit visual profile for a new upload batch"
    )
    args = parser.parse_args()
    if not args.collection and not args.files:
        parser.error("Supply video files or --collection")
    verify(args)
