import asyncio
from contextlib import asynccontextmanager
import logging

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from src.core.config import settings
from src.api.routers import (
    accounts,
    authors,
    chat,
    ingest,
    llm_calls,
    rag,
    videos,
    collections,
)
from src.services.accounts import CapacityError
from src.services.collection_worker import worker

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    tasks = []
    if settings.RUN_EMBEDDED_WORKER:
        tasks = [
            asyncio.create_task(worker()) for _ in range(settings.COLLECTION_WORKERS)
        ]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(lifespan=lifespan)
origins = [value.strip() for value in settings.APP_ORIGINS.split(",") if value.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-Mind-Request", "Idempotency-Key"],
)


@app.middleware("http")
async def private_responses(request: Request, call_next):
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if (origin and origin not in origins) or request.headers.get(
            "x-mind-request"
        ) != "1":
            return JSONResponse({"detail": "请求来源无效"}, status_code=403)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(CapacityError)
async def capacity(request: Request, exc: CapacityError):
    return JSONResponse({"detail": str(exc)}, status_code=429)


app.include_router(accounts.router)
app.include_router(accounts.ops)
app.include_router(accounts.public)
app.include_router(accounts.imports)
app.include_router(collections.router, dependencies=[Depends(accounts.owner)])
for legacy in (
    ingest.router,
    authors.router,
    videos.router,
    llm_calls.router,
    chat.router,
    rag.router,
):
    app.include_router(legacy, dependencies=[Depends(accounts.administrator)])


@app.get("/health/live")
async def live() -> bool:
    return True


@app.get("/health/ready")
async def ready():
    from sqlalchemy import text
    from src.repositories.collection_repo import sessions

    async with sessions() as db:
        await db.execute(text("SELECT id FROM importbatch LIMIT 0"))
        await db.execute(text("SELECT owner_id FROM collection LIMIT 0"))
        await db.execute(text("SELECT id FROM pendingobject LIMIT 0"))
        await db.execute(text("SELECT id FROM detachedasset LIMIT 0"))
        await db.execute(text("SELECT collection_id FROM mediawindow LIMIT 0"))
        await db.execute(text("SELECT folder_id, activity FROM collectionmember LIMIT 0"))
        await db.execute(text("SELECT asset_id, folder_id FROM conversationexchange LIMIT 0"))
        await db.execute(text("SELECT report_signature FROM libraryfolder LIMIT 0"))
    return True
