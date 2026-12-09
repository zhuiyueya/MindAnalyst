"""Routing, temporal provenance and collection boundaries without external services."""

import unittest
from unittest.mock import AsyncMock, patch
from pathlib import Path
from src.adapters.media.collection_media import subtitles
from src.adapters.sources.bilibili.collection_video import canonical_url
from src.domain.collections import Cue, Interval, Note, Probe, Route
from src.models.collections import VideoAnalysis
from src.services import collection_analysis as analysis


class TimelineTests(unittest.TestCase):
    def test_windows_keep_absolute_offsets_and_cover_end(self):
        spans = list(analysis.windows(4, 13.5, 4, 1))
        self.assertEqual(
            [(w.start, w.end) for w in spans], [(4, 8), (7, 11), (10, 13.5)]
        )

    def test_music_markers_are_not_speech_evidence(self):
        self.assertFalse(analysis.intelligible("🎼。下。。🎼。"))
        self.assertFalse(analysis.intelligible("🎼。"))
        self.assertTrue(analysis.intelligible("开始"))
        self.assertTrue(analysis.intelligible("🎼 接下来开始推导函数。"))

    def test_only_fill_gaps_between_valid_subtitles(self):
        cues = [Cue(start=0, end=10, text="甲"), Cue(start=22, end=30, text="乙")]
        self.assertEqual(
            analysis.missing_speech(cues, 30), [Interval(start=10, end=22)]
        )

    def test_reject_links_outside_bilibili(self):
        with self.assertRaises(ValueError):
            canonical_url("https://example.com/video/BV12345")
        self.assertEqual(
            canonical_url("https://www.bilibili.com/video/BV12345/?p=2&t=30"),
            "https://www.bilibili.com/video/BV12345?p=2",
        )

    def test_srt_parser_preserves_fractional_times_and_multi_line_text(self):
        info = Probe(
            duration=10, audio=False, subtitle_index=1, mime="video/mp4", playable=True
        )
        with patch(
            "src.adapters.media.collection_media.ffmpeg",
            return_value=b"1\n00:00:03,125 --> 00:00:05,200\none\ntwo\n",
        ):
            (cue,) = subtitles(Path("clip"), info)
            self.assertEqual((cue.start, cue.end, cue.text), (3.125, 5.2, "one\ntwo"))


class VisualRoutingTests(unittest.IsolatedAsyncioTestCase):
    async def test_six_policy_and_text_combinations(self):
        for policy in ("auto", "on", "off"):
            for has_text in (True, False):
                with self.subTest(policy=policy, has_text=has_text):
                    info = Probe(
                        duration=8,
                        audio=False,
                        subtitle_index=None,
                        mime="video/mp4",
                        playable=True,
                    )
                    cue = Cue(start=0, end=8, text="测试原句")
                    job = VideoAnalysis(
                        id="j", asset_id="a", policy=policy, title="测试"
                    )
                    classify = AsyncMock(
                        return_value=Route(visual=False, reason="口播内容")
                    )
                    visual = AsyncMock(
                        return_value=[Note(track="visual", start=0, end=8, text="画面")]
                    )

                    async def uncached(key, asset_id, produce):
                        return await produce()

                    with (
                        patch.object(analysis.media, "probe", return_value=info),
                        patch.object(
                            analysis.media,
                            "subtitles",
                            return_value=[cue] if has_text else [],
                        ),
                        patch.object(analysis.collection_model(), "generate", classify),
                        patch.object(analysis, "observe", visual),
                        patch.object(analysis, "cached_window", uncached),
                    ):
                        issues = []
                        notes = await analysis.collect_notes(Path("clip"), job, issues)
                    self.assertEqual(
                        classify.await_count, int(policy == "auto" and has_text)
                    )
                    self.assertEqual(
                        visual.await_count,
                        int(policy == "on" or (policy == "auto" and not has_text)),
                    )
                    self.assertEqual(
                        any(n.track == "subtitle" for n in notes), has_text
                    )
                    self.assertEqual("没有音轨" in issues, not has_text)

    async def test_failed_window_retains_other_global_timestamps(self):
        job = VideoAnalysis(
            id="j",
            asset_id="asset",
            title="录屏",
            policy="on",
            visual_model="qwen-vl-frames",
        )
        info = Probe(duration=95, audio=False, mime="video/mp4", playable=True)

        async def cached(key, asset_id, produce):
            return await produce()

        async def observe_window(path, w, model_id):
            if w.start == 0:
                raise ValueError("provider unavailable")
            return [Note(track="visual", start=w.start, end=w.end, text="可辨认的画面")]

        with (
            patch.object(analysis.media, "probe", return_value=info),
            patch.object(analysis.media, "subtitles", return_value=[]),
            patch.object(analysis, "cached_window", cached),
            patch.object(analysis, "observe", observe_window),
        ):
            issues = []
            notes = await analysis.collect_notes(Path("clip"), job, issues)
        self.assertEqual([(n.start, n.end) for n in notes], [(89, 95)])
        self.assertTrue(any("0–90s" in issue for issue in issues))

    async def test_clip_observations_use_original_video_clock(self):
        from src.domain.collections import VisualOutput

        generated = VisualOutput(events=[Cue(start=1, end=4, text="界面打开")])
        with (
            patch.object(analysis.media, "visual_clip"),
            patch.object(
                analysis.collection_model(),
                "generate",
                AsyncMock(return_value=generated),
            ),
        ):
            (note,) = await analysis.observe(
                Path("source.mp4"),
                Interval(start=120, end=125),
                model_id="qwen-vl-frames",
            )
        self.assertEqual((note.start, note.end, note.track), (121, 124, "visual"))


class TimestampQuestionTests(unittest.IsolatedAsyncioTestCase):
    def test_explicit_seconds_override_playback(self):
        from src.domain.collections import Playback, Question
        from src.services.collection_agent import requested_position, SpeechAt

        question = Question(
            question="1:45 讲了啥？", playback=Playback(asset_id="a", seconds=240)
        )
        self.assertEqual(
            requested_position(question, SpeechAt(tool="read_speech_at", seconds=105)),
            ("a", 105),
        )
        self.assertEqual(
            requested_position(question, SpeechAt(tool="read_speech_at")), ("a", 240)
        )
        with self.assertRaises(ValueError):
            requested_position(question, SpeechAt(tool="read_speech_at", asset_id="b"))

    async def test_chat_reads_timestamp_with_no_player_and_returns_source(self):
        from src.domain.collections import CollectionView, Evidence, Question, Turn
        from src.services import collection_agent as agent

        question = Question(
            question="就讲美国那个视频",
            history=[Turn(role="user", text="这个视频 1:45 讲了啥？")],
        )
        view = CollectionView(
            id="scope", name="资料集", members=[], report=None, report_status="waiting"
        )
        note = Evidence(
            id="ref",
            asset_id="a",
            start=90,
            end=135,
            track="asr",
            approximate=True,
            text="讲的是检察人员流失。",
        )
        lookup = agent.SpeechAt(tool="read_speech_at", asset_id="a", seconds=105)
        decisions = [
            agent.Decision(action=lookup),
            agent.Decision(
                action=agent.Finish(tool="answer", text=note.text, citations=[note.id])
            ),
        ]
        with (
            patch.object(
                agent.collection_service, "detail", AsyncMock(return_value=view)
            ),
            patch.object(agent, "source_status", AsyncMock(return_value=[])),
            patch.object(
                agent.collection_model(), "generate", AsyncMock(side_effect=decisions)
            ),
            patch.object(
                agent, "read_speech_at", AsyncMock(return_value=[note])
            ) as read,
            patch.object(agent, "inspect", AsyncMock()) as inspect,
        ):
            result = await agent.answer("scope", question)
        read.assert_awaited_once_with("scope", question, lookup)
        inspect.assert_not_called()
        self.assertEqual((result.tools, result.citations), (["read_speech_at"], [note]))

    async def test_video_chat_binds_model_tools_to_the_open_video(self):
        from contextlib import asynccontextmanager
        from types import SimpleNamespace
        from uuid import uuid4
        from src.domain.collections import Question
        from src.services import collection_agent as agent

        member = SimpleNamespace(
            asset_id="first",
            title="第一条",
            author=None,
            status="ready",
            part=1,
            duration=12,
            short="摘要",
        )

        @asynccontextmanager
        async def scoped_repo():
            yield SimpleNamespace(member=AsyncMock(return_value=member))

        decisions = [
            agent.VideoDecision(
                action=agent.Search(
                    tool="search_evidence", query="原话", asset_id="second"
                )
            ),
            agent.VideoDecision(
                action=agent.Finish(tool="answer", text="已读取", citations=[])
            ),
        ]
        with (
            patch.object(agent, "repository", scoped_repo),
            patch.object(
                agent.collection_model(), "generate", AsyncMock(side_effect=decisions)
            ),
            patch.object(agent, "search", AsyncMock(return_value=([], []))) as search,
            patch.object(agent.collection_service, "detail", AsyncMock()) as detail,
        ):
            question = Question(question="他说了什么", message_id=uuid4())
            await agent.answer("collection", question, "first")
        self.assertEqual(search.await_args.args[1].asset_id, "first")
        detail.assert_not_awaited()

    def test_time_followup_resolves_single_work_after_report_overview(self):
        from src.domain.collections import MemberInfo, Question, Turn
        from src.services.collection_agent import timestamp_request

        def member(aid):
            return MemberInfo(
                asset_id=aid,
                title=aid + ".mp4",
                author=None,
                part=1,
                duration=150,
                job="job",
                status="ready",
                policy="off",
                reason="",
                issues=[],
                short="",
                detail="",
                citations=[],
            )

        members = [member("united-states-video"), member("other-video")]
        q = Question(
            question="这个视频 1:45 讲了啥？",
            history=[
                Turn(
                    role="assistant",
                    text="美国反腐视频（united-states-video.mp4）的分段分析如下。",
                ),
                Turn(role="user", text="报告原文是啥？"),
                Turn(role="assistant", text="资料集整合了多部作品。"),
            ],
        )
        action = timestamp_request(q, members)
        self.assertEqual(
            (action.asset_id, action.seconds), ("united-states-video", 105)
        )
        self.assertIsNone(
            timestamp_request(Question(question=q.question), members).asset_id
        )
