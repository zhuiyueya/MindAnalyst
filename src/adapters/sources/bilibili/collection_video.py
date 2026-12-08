"""Download playable Bilibili parts and embed available text subtitles."""

import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from pydantic import BaseModel
from src.domain.collections import DTO


def canonical_url(value: str) -> str:
    url = urlsplit(value.strip())
    path = url.path.strip("/")
    if (
        url.scheme in {"http", "https"}
        and url.hostname == "space.bilibili.com"
        and re.fullmatch(r"\d+(?:/upload/video|/video)?", path)
    ):
        return "https://space.bilibili.com/" + path.split("/", 1)[0]
    if url.scheme in {"http", "https"} and url.hostname in {
        "www.bilibili.com",
        "bilibili.com",
        "m.bilibili.com",
    }:
        match = re.fullmatch(r"video/(BV[a-zA-Z0-9]+|av\d+)", path)
        if match:
            part = parse_qs(url.query).get("p", [""])[0]
            suffix = "?p=" + part if part.isdigit() and int(part) > 0 else ""
            return f"https://www.bilibili.com/video/{match[1]}{suffix}"
    raise ValueError("请使用 B 站视频链接或作者主页链接")


class Download(DTO):
    path: Path
    title: str
    author: str | None
    external_id: str
    part: int


class Metadata(BaseModel):
    id: str
    title: str
    uploader: str | None = None
    playlist_index: int | None = None


def download(url: str, directory: Path) -> list[Download]:
    canonical = canonical_url(url)
    if urlsplit(canonical).hostname == "space.bilibili.com":
        raise ValueError("请先展开作者作品清单")
    directory.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--ignore-config",
        "--no-progress",
        "--restrict-filenames",
        "--write-info-json",
        "--no-write-playlist-metafiles",
        "--write-subs",
        "--write-auto-subs",
        "--sub-langs",
        "zh.*,ai-zh",
        "--embed-subs",
        "--remux-video",
        "mkv",
        "-o",
        str(directory / "%(id)s.%(ext)s"),
        canonical,
    ]
    subprocess.run(command, check=True, capture_output=True, timeout=1800)
    parts = []
    for path in sorted(directory.glob("*.info.json")):
        meta = Metadata.model_validate_json(path.read_bytes())
        target = path.with_name(path.name.removesuffix(".info.json") + ".mkv")
        if not target.is_file():
            raise ValueError("未取得可播放的分 P 文件")
        requested = parse_qs(urlsplit(canonical).query).get("p", ["1"])[0]
        parts.append(
            Download(
                path=target,
                title=meta.title,
                author=meta.uploader,
                external_id=meta.id,
                part=meta.playlist_index or int(requested),
            )
        )
    if not parts:
        raise ValueError("没有可下载的作品")
    return parts
