import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from src.core.config import settings
from src.domain.collections import (
    Answer,
    CollectionCard,
    CollectionInfo,
    CollectionInput,
    CollectionView,
    Policy,
    Question,
    Receipt,
    Snapshot,
    SourceDefaults,
    SourceInput,
    SourceStatus,
    SourceReceipt,
    VideoView,
    VisualProfile,
)
from src.services import collection_service as service
from src.services.collection_sources import (
    queue_source,
    source_status,
    remove_source,
    source_defaults,
)

from fastapi.routing import APIRoute
from fastapi.responses import Response


class CollectionRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request):
            try:
                return await handler(request)
            except LookupError as exc:
                raise HTTPException(404, str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc

        return handle


router = APIRouter(
    route_class=CollectionRoute, prefix="/api/v1/collections", tags=["collections"]
)


@router.get("")
async def collections() -> list[CollectionCard]:
    return await service.list_collections()


@router.post("", status_code=201)
async def create(request: CollectionInput) -> CollectionInfo:
    return await service.create(request)


@router.get("/source-defaults")
async def defaults() -> SourceDefaults:
    return source_defaults()


@router.get("/visual-profiles")
async def visual_profiles() -> list[VisualProfile]:
    return service.visual_profiles()


@router.get("/{cid}")
async def detail(cid: str) -> CollectionView:
    return await service.detail(cid)


@router.post("/{cid}/uploads", status_code=202)
async def upload(
    cid: str,
    file: UploadFile = File(...),
    policy: Policy | None = Form(None),
    author: str | None = Form(None, max_length=160),
    visual_model: str | None = Form(None, max_length=160),
) -> Receipt:
    title = Path(file.filename or "上传视频").name[:255]
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "upload"
        size = 0
        with path.open("wb") as out:
            while data := await file.read(1024 * 1024):
                size += len(data)
                if size > settings.COLLECTION_UPLOAD_MB * 1024 * 1024:
                    raise HTTPException(413, "视频超过上传大小限制")
                await asyncio.to_thread(out.write, data)
        return await service.attach_file(
            cid, path, title, author, policy, visual_model=visual_model
        )


@router.get("/{cid}/videos/{aid}/preview.jpg", response_class=Response)
async def preview(cid: str, aid: str) -> Response:
    frame = await service.preview(cid, aid)
    return Response(
        frame.jpeg,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=86400"},
    )


@router.get("/{cid}/videos/{aid}")
async def video(cid: str, aid: str) -> VideoView:
    return await service.video(cid, aid)


@router.post("/{cid}/videos/{aid}/retry", status_code=202)
async def retry(
    cid: str, aid: str, policy: Policy | None = None, visual_model: str | None = None
) -> Receipt:
    return await service.retry(cid, aid, policy, visual_model)


@router.post("/{cid}/reports/refresh", status_code=202)
async def refresh_report(cid: str) -> Receipt:
    return await service.refresh_report(cid)


@router.get("/{cid}/reports")
async def reports(cid: str) -> list[Snapshot]:
    return await service.snapshots(cid)


@router.post("/{cid}/sources", status_code=202)
async def source(
    cid: str, request: SourceInput, refresh: bool = False
) -> SourceReceipt:
    return await queue_source(cid, request, refresh)


@router.get("/{cid}/sources")
async def sources(cid: str) -> list[SourceStatus]:
    return await source_status(cid)


@router.post("/{cid}/chat")
async def chat(cid: str, request: Question) -> Answer:
    from src.services.collection_agent import answer

    return await answer(cid, request)


@router.delete("/{cid}/sources/{sid}", status_code=204)
async def detach_source(cid: str, sid: str):
    await remove_source(cid, sid)


@router.delete("/{cid}/videos/{aid}", status_code=204)
async def detach_video(cid: str, aid: str):
    await service.remove_member(cid, aid)
