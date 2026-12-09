from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from src.core.config import settings
from src.domain.account import (
    BatchStart,
    BatchReceipt,
    BatchState,
    QueuePage,
    DeviceSession,
    TicketText,
    TicketView,
    MeterTotal,
    AccountUsage,
    ImportOptions,
    LoginEmail,
    Principal,
    Verification,
    OpsTask,
)
from src.services import import_batches, accounts, library_lifecycle, operations

router = APIRouter(prefix="/api/v1/account", tags=["account"])
ops = APIRouter(prefix="/api/v1/ops", tags=["operations"])
COOKIE = "ma_session"


async def identity(request: Request) -> Principal:
    user = await accounts.current(request.cookies.get(COOKIE, ""))
    if not user:
        raise HTTPException(401, "请登录后继续")
    return user


async def owner(request: Request, user: Principal = Depends(identity)) -> Principal:
    cid = request.path_params.get("cid")
    if cid and not await accounts.owns(user, cid):
        raise HTTPException(404, "资料不存在")
    return user


async def administrator(user: Principal = Depends(identity)) -> Principal:
    if not user.admin:
        raise HTTPException(403, "需要运营权限")
    return user


@router.get("/me")
async def me(request: Request) -> Principal | None:
    return await accounts.current(request.cookies.get(COOKIE, ""))


@router.post("/code", status_code=204)
async def code(data: LoginEmail, request: Request):
    try:
        await accounts.send_code(data.email, request.client.host)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/verify")
async def verify(data: Verification, request: Request, response: Response) -> Principal:
    try:
        result = await accounts.verify(data, request.client.host)
    except accounts.CapacityError:
        raise
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    response.set_cookie(
        COOKIE,
        result.token,
        httponly=True,
        secure=settings.SESSION_SECURE,
        samesite="lax",
        max_age=settings.SESSION_TTL_S,
        path="/",
    )
    return result.user


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response):
    await accounts.logout(request.cookies.get(COOKIE, ""))
    response.delete_cookie(
        COOKIE, path="/", secure=settings.SESSION_SECURE, httponly=True, samesite="lax"
    )


@ops.get("/tasks")
async def tasks(user: Principal = Depends(administrator)) -> list[OpsTask]:
    return await accounts.ops_tasks()


@ops.post("/tasks/{job}/retry", status_code=204)
async def retry(job: str, user: Principal = Depends(administrator)):
    if not await accounts.ops_retry(user, job):
        raise HTTPException(409, "该任务当前无法重试")


@router.get("/usage")
async def usage(user: Principal = Depends(identity)) -> AccountUsage:
    return await accounts.usage(user.id)


public = APIRouter(prefix="/api/v1/public", tags=["public"])


@public.get("/import-options")
async def import_options() -> ImportOptions:
    return ImportOptions(
        author_default=min(
            settings.BILIBILI_AUTHOR_IMPORT_LIMIT, settings.PUBLIC_AUTHOR_MAX
        ),
        author_max=settings.PUBLIC_AUTHOR_MAX,
        items_max=settings.IMPORT_BATCH_MAX,
        upload_mb=settings.COLLECTION_UPLOAD_MB,
    )


@router.delete("/me", status_code=204)
async def delete_account(
    data: Verification, response: Response, user: Principal = Depends(identity)
):
    if data.email != user.email or not await accounts.confirm_removal(data):
        raise HTTPException(422, "请用当前账号的有效验证码确认")
    try:
        await library_lifecycle.erase(user.id, None)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    response.delete_cookie(
        COOKIE, path="/", secure=settings.SESSION_SECURE, httponly=True, samesite="lax"
    )


@router.post("/feedback", status_code=201)
async def feedback(data: TicketText, user: Principal = Depends(identity)) -> TicketView:
    return await operations.feedback(user, data.text)


@router.get("/feedback")
async def my_feedback(user: Principal = Depends(identity)) -> list[TicketView]:
    return await operations.tickets(user.id)


@ops.get("/feedback")
async def all_feedback(user: Principal = Depends(administrator)) -> list[TicketView]:
    return await operations.tickets(None)


@ops.post("/feedback/{key}/reply", status_code=204)
async def respond(key: str, data: TicketText, user: Principal = Depends(administrator)):
    if not await operations.reply(user, key, data.text):
        raise HTTPException(404, "反馈不存在")


@ops.get("/usage")
async def model_usage(user: Principal = Depends(administrator)) -> list[MeterTotal]:
    return await operations.totals()


@router.get("/sessions")
async def devices(
    request: Request, user: Principal = Depends(identity)
) -> list[DeviceSession]:
    return await accounts.devices(user, request.cookies[COOKIE])


@router.delete("/sessions/others", status_code=204)
async def revoke_others(request: Request, user: Principal = Depends(identity)):
    await accounts.revoke_others(user, request.cookies[COOKIE])


imports = APIRouter(prefix="/api/v2/imports", tags=["imports"])


@imports.post("", status_code=202)
async def submit_batch(
    data: BatchStart, user: Principal = Depends(identity)
) -> BatchReceipt:
    try:
        return await import_batches.submit(user.id, data)
    except accounts.CapacityError:
        raise
    except import_batches.BatchConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(404, "资料不存在") from exc


@imports.get("/queue")
async def personal_queue(
    user: Principal = Depends(identity), focus: str | None = None,
    offset: int = Query(0, ge=0), limit: int = Query(15, ge=1, le=50),
) -> QueuePage:
    return await import_batches.queue(user.id, focus, offset, limit)


@imports.get("/{key}")
async def import_receipt(key: str, user: Principal = Depends(identity)) -> BatchState:
    try:
        return await import_batches.state(user.id, key)
    except LookupError as exc:
        raise HTTPException(404, "回执不存在") from exc
