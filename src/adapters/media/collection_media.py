"""Local media extraction. Every time returned by this adapter is in seconds."""

from __future__ import annotations

import hashlib
import subprocess
import re
from pathlib import Path
from pydantic import BaseModel, Field
from src.core.config import settings
from src.domain.collections import Cue, Interval, Probe


class Stream(BaseModel):
    index: int
    codec_type: str
    codec_name: str = ""


class Format(BaseModel):
    duration: float = Field(gt=0, allow_inf_nan=False)
    format_name: str


class Inspection(BaseModel):
    streams: list[Stream]
    format: Format


def probe(path: Path) -> Probe:
    output = subprocess.run(
        [
            settings.COLLECTION_FFPROBE,
            "-v",
            "error",
            "-protocol_whitelist",
            "file,pipe",
            "-format_whitelist",
            "mov,matroska,webm,avi,mpegts,mpeg,flv,asf,ogg",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        timeout=settings.MEDIA_PROCESS_TIMEOUT_S,
        check=True,
    )
    info = Inspection.model_validate_json(output.stdout)
    video = next((s for s in info.streams if s.codec_type == "video"), None)
    if not video:
        raise ValueError("文件中没有视频轨道")
    subtitles = next(
        (
            s.index
            for s in info.streams
            if s.codec_type == "subtitle"
            and s.codec_name in {"mov_text", "subrip", "ass", "webvtt", "ssa"}
        ),
        None,
    )
    audio = [s for s in info.streams if s.codec_type == "audio"]
    playable = (
        "mp4" in info.format.format_name
        and video.codec_name == "h264"
        and all(s.codec_name in {"aac", "mp3"} for s in audio)
    )
    return Probe(
        duration=info.format.duration,
        audio=bool(audio),
        subtitle_index=subtitles,
        mime="video/mp4" if playable else "application/octet-stream",
        playable=playable,
    )


def ffmpeg(path: Path, args: list[str], window: Interval | None = None) -> bytes:
    seek = ["-ss", str(window.start)] if window else []
    length = ["-t", str(window.end - window.start)] if window else []
    result = subprocess.run(
        [
            settings.ASR_FFMPEG_BIN,
            "-nostdin",
            "-v",
            "error",
            "-y",
            *seek,
            "-protocol_whitelist",
            "file,pipe",
            "-format_whitelist",
            "mov,matroska,webm,avi,mpegts,mpeg,flv,asf,ogg",
            "-i",
            str(path),
            *length,
            *args,
        ],
        capture_output=True,
        timeout=settings.MEDIA_PROCESS_TIMEOUT_S,
        check=True,
    )
    return result.stdout


def subtitles(path: Path, info: Probe) -> list[Cue]:
    if info.subtitle_index is None:
        return []
    raw = ffmpeg(path, ["-map", f"0:{info.subtitle_index}", "-f", "srt", "-"]).decode(
        "utf-8-sig"
    )

    def seconds(value: str) -> float:
        h, m, s = value.replace(",", ".").split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)

    cues = []
    for block in re.split(r"\n\s*\n", raw.replace("\r", "").strip()):
        match = re.search(
            r"(\d+:\d+:\d+,\d+) --> (\d+:\d+:\d+,\d+).*\n([\s\S]+)", block
        )
        if match:
            start, end = seconds(match[1]), min(seconds(match[2]), info.duration)
            text = re.sub(r"<[^>]+>", "", match[3]).strip()
            if end > start and text:
                cues.append(Cue(start=start, end=end, text=text))
    return sorted(cues, key=lambda cue: cue.start)


def visual_clip(
    path: Path, target: Path, window: Interval, *, detailed: bool = False
) -> None:
    fps = (
        max(12, settings.COLLECTION_VISUAL_FPS)
        if detailed
        else settings.COLLECTION_VISUAL_FPS
    )
    width = settings.COLLECTION_VISUAL_WIDTH
    ffmpeg(
        path,
        [
            "-an",
            "-vf",
            f"fps={fps},scale='min({width},iw)':-2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(target),
        ],
        window,
    )


def preview_frame(media_url: str, duration: float) -> SampledFrame:
    # The source is the server-issued playback URL; an input seek uses range requests.
    seconds = min(duration * 0.15, max(0, duration - 0.5))
    try:
        result = subprocess.run(
            [
                settings.ASR_FFMPEG_BIN,
                "-nostdin",
                "-v",
                "error",
                "-ss",
                str(seconds),
                "-i",
                media_url,
                "-frames:v",
                "1",
                "-vf",
                "scale=480:-2",
                "-f",
                "image2pipe",
                "-c:v",
                "mjpeg",
                "-",
            ],
            capture_output=True,
            check=True,
            timeout=20,
        )
    except (subprocess.SubprocessError, OSError):
        raise ValueError("暂时无法读取视频封面") from None
    return SampledFrame(seconds=seconds, jpeg=result.stdout)


def fingerprint(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


class SampledFrame(BaseModel):
    seconds: float = Field(ge=0)
    jpeg: bytes = Field(min_length=1)


def sample_frames(path: Path, count: int) -> list[SampledFrame]:
    """Extract timestamps across the entire clip, including short final windows."""
    duration = probe(path).duration
    samples = []
    for index in range(count):
        seconds = min(index * duration / count, max(0, duration - 0.25))
        raw = subprocess.run(
            [
                settings.ASR_FFMPEG_BIN,
                "-nostdin",
                "-v",
                "error",
                "-ss",
                str(seconds),
                "-i",
                str(path),
                "-frames:v",
                "1",
                "-f",
                "image2pipe",
                "-c:v",
                "mjpeg",
                "-",
            ],
            check=True,
            capture_output=True,
        ).stdout
        if raw:
            samples.append(SampledFrame(seconds=seconds, jpeg=raw))
    if not samples:
        raise ValueError("采样未取得视频帧")
    return samples
