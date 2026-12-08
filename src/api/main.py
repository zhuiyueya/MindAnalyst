from contextlib import asynccontextmanager
import asyncio
import logging

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.database.db import init_db
from src.api.routers import authors, chat, ingest, llm_calls, rag, videos, collections


load_dotenv()


logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    from src.core.config import settings
    from src.services.collection_worker import worker
    tasks = [asyncio.create_task(worker()) for _ in range(settings.COLLECTION_WORKERS)]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(collections.router)
app.include_router(ingest.router)
app.include_router(authors.router)
app.include_router(videos.router)
app.include_router(llm_calls.router)
app.include_router(chat.router)
app.include_router(rag.router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
