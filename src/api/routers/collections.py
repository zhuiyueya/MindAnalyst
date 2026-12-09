import asyncio
from uuid import UUID
from src.api.routers.accounts import identity
from src.domain.account import Principal, ChatEntry, ChatPage, Rename, UploadProgress, UploadStart
from src.services.accounts import CapacityError
from src.services import conversations, folder_reports, library_lifecycle, uploads
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi import (
    APIRouter,
    Request,
    Depends,
    Header,
    File,
    Query,
    Form,
    HTTPException,
    UploadFile,
)
from src.core.config import settings
from src.domain.collections import (
    Answer,
    FolderInfo,
    FolderReport,
    FolderInput,
    FolderLocation,
    LibraryVideo,
    CollectionCard,
    CollectionInfo,
    CollectionInput,
    CollectionView,
    Policy,
    Playback,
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
            except CapacityError:
                raise
            except LookupError as exc:
                raise HTTPException(404, str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc

        return handle


router = APIRouter(
    route_class=CollectionRoute, prefix="/api/v1/collections", tags=["collections"]
)


@router.get("")
async def collections(user: Principal = Depends(identity)) -> list[CollectionCard]:
    return await service.list_collections(user.id)


@router.post("", status_code=201)
async def create(
    request: CollectionInput,
    user: Principal = Depends(identity),
    idempotency_key: UUID | None = Header(None),
) -> CollectionInfo:
    return await service.create(
        request, user.id, str(idempotency_key) if idempotency_key else None
    )


@router.get("/source-defaults")
async def defaults() -> SourceDefaults:
    return source_defaults()


@router.get("/visual-profiles")
async def visual_profiles() -> list[VisualProfile]:
    return service.visual_profiles()


@router.get("/folders")
async def folders(user: Principal = Depends(identity)) -> list[FolderInfo]:
    return await service.folders(user.id)


@router.post("/folders", status_code=201)
async def create_folder(
    data: FolderInput, user: Principal = Depends(identity)
) -> FolderInfo:
    return await service.create_folder(user.id, data)


@router.get("/folders/{fid}/chat/history")
async def folder_chat_history(
    fid: str, before: str | None = None, user: Principal = Depends(identity)
) -> ChatPage:
    return await conversations.folder_history(user.id, fid, before)


@router.post("/folders/{fid}/chat")
async def ask_folder(
    fid: str, request: Question, user: Principal = Depends(identity)
) -> Answer:
    return await conversations.ask_folder(user.id, fid, request)


@router.get("/folders/{fid}/report")
async def read_folder_report(
    fid: str, user: Principal = Depends(identity)
) -> FolderReport:
    return await folder_reports.folder_report(user.id, fid)


@router.post("/folders/{fid}/report")
async def generate_folder_report(
    fid: str, user: Principal = Depends(identity), force: bool = False
) -> FolderReport:
    return await folder_reports.folder_report(user.id, fid, generate=True, force=force)


@router.get("/library-videos")
async def library_videos(
    user: Principal = Depends(identity),
    limit: int | None = Query(default=None, ge=1, le=100),
) -> list[LibraryVideo]:
    return await service.library_videos(user.id, limit)


@router.get("/{cid}/videos/{aid}/folder")
async def location(cid: str, aid: str) -> FolderLocation:
    return await service.video_location(cid, aid)


@router.put("/{cid}/videos/{aid}/folder", status_code=204)
async def move(
    cid: str, aid: str, location: FolderLocation, user: Principal = Depends(identity)
):
    await service.move_video(user.id, cid, aid, location.folder_id)


@router.post("/{cid}/videos/{aid}/open", status_code=204)
async def open_video(cid: str, aid: str):
    # Earlier clients send this on navigation. Validate membership without changing recency.
    await service.video_location(cid, aid)


@router.get("/{cid}")
async def detail(cid: str) -> CollectionView:
    return await service.detail(cid)


@router.post("/{cid}/uploads", status_code=202)
async def upload(
    cid: str,
    file: UploadFile = File(...),
    user: Principal = Depends(identity),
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
            cid, path, title, author, policy, visual_model=visual_model, upload=True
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
async def chat(
    cid: str, request: Question, user: Principal = Depends(identity)
) -> Answer:
    return await conversations.ask(user.id, cid, request)


@router.get("/{cid}/chat")
async def transcript(cid: str) -> list[ChatEntry]:
    return await conversations.history(cid)


@router.post("/{cid}/videos/{aid}/chat")
async def ask_video(cid: str, aid: str, request: Question, user: Principal = Depends(identity)) -> Answer:
    return await conversations.ask(user.id, cid, request, aid)


@router.get("/{cid}/videos/{aid}/chat/history")
async def video_chat_history(cid: str, aid: str, before: str | None = None) -> ChatPage:
    return await conversations.video_history(cid, aid, before)


@router.get("/{cid}/videos/{aid}/chat")
async def video_transcript(cid: str, aid: str) -> list[ChatEntry]:
    await service.video_location(cid, aid)
    return await conversations.history(cid, aid)


@router.delete("/{cid}/sources/{sid}", status_code=204)
async def detach_source(cid: str, sid: str):
    await remove_source(cid, sid)


@router.delete("/{cid}/videos/{aid}", status_code=204)
async def detach_video(cid: str, aid: str):
    await service.remove_member(cid, aid)


@router.patch("/{cid}", status_code=204)
async def rename(cid: str, data: Rename, user: Principal = Depends(identity)):
    await library_lifecycle.rename(user.id, cid, data.name)


@router.delete("/{cid}", status_code=204)
async def erase(cid: str, user: Principal = Depends(identity)):
    await library_lifecycle.erase(user.id, cid)


@router.post("/{cid}/upload-sessions", status_code=201)
async def begin_upload(
    cid: str, data: UploadStart, user: Principal = Depends(identity)
) -> UploadProgress:
    return await uploads.start(user.id, cid, data)


@router.put("/{cid}/upload-sessions/{key}")
async def append_upload(
    cid: str,
    key: str,
    offset: int,
    request: Request,
    user: Principal = Depends(identity),
) -> UploadProgress:
    chunk = bytearray()
    async for part in request.stream():
        if len(chunk) + len(part) > settings.UPLOAD_CHUNK_MB * 1048576:
            raise HTTPException(413, "上传片段过大")
        chunk.extend(part)
    return await uploads.append(user.id, cid, key, offset, bytes(chunk))


@router.post("/{cid}/upload-sessions/{key}/complete", status_code=202)
async def finish_upload(
    cid: str, key: str, user: Principal = Depends(identity)
) -> Receipt:
    return await uploads.complete(user.id, cid, key)


@router.delete("/{cid}/upload-sessions/{key}", status_code=204)
async def cancel_upload(cid: str, key: str, user: Principal = Depends(identity)):
    await uploads.cancel(user.id, cid, key)


@router.put("/{cid}/position", status_code=204)
async def remember(cid: str, playback: Playback | None = None):
    await service.remember(cid, playback)
