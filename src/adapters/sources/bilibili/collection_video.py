"""Download playable Bilibili parts and embed available text subtitles."""

import logging
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import httpx
from pydantic import BaseModel, Field, HttpUrl, PositiveInt, ValidationError
from src.core.config import settings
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


class PublicPart(DTO):
    bvid: str = Field(pattern=r"^BV[A-Za-z0-9]+$")
    cid: PositiveInt
    page: PositiveInt
    duration: PositiveInt
    published: PositiveInt
    title: str = Field(min_length=1)
    author: str
    subtitles: tuple[str, ...]

    @property
    def url(self) -> str:
        return f"https://www.bilibili.com/video/{self.bvid}?p={self.page}"


class Page(BaseModel):
    cid: PositiveInt
    page: PositiveInt
    duration: PositiveInt
    part: str


class Owner(BaseModel):
    name: str


class Rights(BaseModel):
    pay: int
    ugc_pay: int
    is_stein_gate: int
    is_upower_exclusive: int = 0
    arc_pay: int = 0


class SubtitleInfo(BaseModel):
    id: int
    lan: str


class SubtitleList(BaseModel):
    list: list[SubtitleInfo]


class View(BaseModel):
    aid: PositiveInt
    bvid: str = Field(pattern=r"^BV[A-Za-z0-9]+$")
    state: int
    rights: Rights
    redirect_url: str = ""
    title: str
    owner: Owner
    pubdate: PositiveInt
    pages: list[Page] = Field(min_length=1)
    subtitle: SubtitleList | None = None


class ViewResponse(BaseModel):
    code: int
    data: View | None = None


class StreamSegment(BaseModel):
    url: HttpUrl
    length: PositiveInt


class PlayInfo(BaseModel):
    timelength: PositiveInt
    is_preview: bool = False
    durl: list[StreamSegment]


class PlayResponse(BaseModel):
    code: int
    data: PlayInfo | None = None


def anonymous_playable(part: PublicPart) -> bool:
    # Ask for a progressive stream manifest only. Never fetch or persist its signed URLs.
    try:
        response = httpx.get(
            settings.BILIBILI_PLAY_URL,
            params={"bvid": part.bvid, "cid": part.cid, "fnval": 0, "qn": 16},
            headers={"User-Agent": settings.BILIBILI_USER_AGENT, "Referer": part.url},
            timeout=settings.BILIBILI_HTTP_TIMEOUT_S,
        )
        response.raise_for_status()
        play = PlayResponse.model_validate_json(response.content)
    except (httpx.HTTPError, ValidationError) as exc:
        logging.getLogger(__name__).info(
            "Anonymous playback unavailable (%s)", type(exc).__name__
        )
        return False
    data = play.data
    if play.code or not data or data.is_preview or not data.durl:
        return False
    # The view API rounds duration to seconds. The stream manifest uses milliseconds.
    return (
        abs(data.timelength - 1000 * part.duration) <= 1000
        and abs(sum(segment.length for segment in data.durl) - data.timelength) <= 1000
    )


def public_parts(url: str) -> list[PublicPart] | None:
    """Only an anonymous view response may authorize a cross-account cache lookup."""
    canonical = urlsplit(canonical_url(url))
    work = canonical.path.rsplit("/", 1)[-1]
    params = {"aid": work[2:]} if work.startswith("av") else {"bvid": work}
    try:
        response = httpx.get(
            settings.BILIBILI_VIEW_URL,
            params=params,
            headers={"User-Agent": settings.BILIBILI_USER_AGENT},
            timeout=settings.BILIBILI_HTTP_TIMEOUT_S,
        )
        response.raise_for_status()
        view = ViewResponse.model_validate_json(response.content)
    except (httpx.HTTPError, ValidationError) as exc:
        logging.getLogger(__name__).info(
            "Bilibili public view unavailable (%s)", type(exc).__name__
        )
        return None
    data = view.data
    if (
        view.code
        or not data
        or data.state
        or data.redirect_url
        or any(data.rights.model_dump().values())
    ):
        return None
    if work not in (data.bvid, f"av{data.aid}"):
        raise ValueError("B 站返回的作品与链接不一致")
    requested = parse_qs(canonical.query).get("p")
    subs = (
        tuple(sorted(f"{s.lan}/{s.id}" for s in data.subtitle.list))
        if data.subtitle
        else ()
    )
    parts = [
        PublicPart(
            bvid=data.bvid,
            cid=p.cid,
            page=p.page,
            duration=p.duration,
            published=data.pubdate,
            author=data.owner.name,
            subtitles=subs,
            title=data.title
            if len(data.pages) == 1
            else f"{data.title} p{p.page:02d} {p.part}",
        )
        for p in data.pages
        if not requested or p.page == int(requested[0])
    ]
    if not parts:
        raise ValueError("作品中没有该分 P")
    return parts if all(anonymous_playable(part) for part in parts) else None


def download_public(part: PublicPart, directory: Path) -> Path:
    downloads = download(part.url, directory)
    if len(downloads) != 1 or downloads[0].external_id != f"{part.bvid}_p{part.page}":
        raise ValueError("下载结果与请求的分 P 不一致")
    # yt-dlp identifies the page by its index. Recheck CID after downloading
    # in case the publisher reordered or replaced a page during transfer.
    if public_parts(part.url) != [part]:
        raise ValueError("下载期间作品信息发生变化或无法复核，请重试")
    return downloads[0].path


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
