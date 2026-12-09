import os
from pathlib import Path
from pydantic import BaseModel, Field
from src.core.config import settings


class Part(BaseModel):
    upload_id: str = Field(pattern=r"^[a-f0-9]{64}$")


def local_file(part: Part) -> Path:
    return Path(settings.UPLOAD_SPOOL) / part.upload_id / "video"


def write(part: Part, offset: int, data: bytes) -> None:
    path = local_file(part)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("r+b" if path.exists() else "w+b") as out:
        if out.seek(0, os.SEEK_END) < offset:
            raise ValueError("上传暂存文件已丢失，请重新选择视频")
        out.seek(offset)
        out.write(data)
        out.truncate()
        out.flush()
        os.fsync(out.fileno())


def discard(part: Part):
    path = local_file(part)
    for child in (path, path.with_name("playback.mp4")):
        child.unlink(missing_ok=True)
    if path.parent.exists():
        path.parent.rmdir()
