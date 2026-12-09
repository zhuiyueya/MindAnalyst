import asyncio
from src.adapters.storage.service import StoredObjectRef
from src.core.config import settings
from src.repositories import library_lifecycle as repo
from src.services.collection_analysis import storage


async def clean_objects():
    async with repo.pending_objects() as objects:
        for key in objects:
            await asyncio.to_thread(
                storage().remove,
                StoredObjectRef(bucket=settings.MINIO_BUCKET_NAME, object_name=key),
            )


async def rename(owner: str, cid: str, name: str):
    await repo.rename(owner, cid, name.strip())


async def erase(owner: str, cid: str | None):
    await repo.erase(owner, cid)
