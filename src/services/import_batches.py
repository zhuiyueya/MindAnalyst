import time
from src.core.config import settings
from src.domain.account import BatchStart, BatchReceipt, BatchState, QueuePage
from src.domain.collections import CollectionInput
from src.adapters.sources.bilibili.collection_video import canonical_url
from src.models.accounts import ImportBatch
from src.models.collections import Collection
from src.repositories import import_queue
from src.repositories.collection_repo import digest, repository
from src.services.collection_sources import enqueue, source_status


class BatchConflict(ValueError):
    pass


def default_analysis(data: BatchStart) -> CollectionInput:
    single = len(data.sources) + len(data.filenames) == 1
    name = "视频笔记" if single else "视频主题"
    if single and data.sources:
        url = canonical_url(data.sources[0].url)
        if url.startswith("https://space.bilibili.com/"):
            mid = url.rsplit("/", 1)[1]
            return CollectionInput(name=f"作者 {mid}", kind="author", author=mid)
    if single and data.filenames:
        name = data.filenames[0][:160]
    return CollectionInput(name=name, single_video=single)


async def submit(owner: str, data: BatchStart) -> BatchReceipt:
    if len(data.sources) + len(data.filenames) > settings.IMPORT_BATCH_MAX:
        raise ValueError("单次提交的资料数量超过上限")
    payload = data.model_dump(mode="json")
    if data.folder_id is None:
        payload.pop("folder_id")  # Keep existing batch receipts replayable.
    signature = digest(payload)
    key = digest("batch", owner, str(data.key))
    async with repository() as repo:
        await repo.lock_batch(key)
        saved = await repo.find(ImportBatch, key)
        if saved:
            if saved.signature != signature:
                raise BatchConflict("此回执已用于另一批资料")
            return BatchReceipt.model_validate(saved)
        if data.target:
            col = await repo.require(Collection, data.target)
            if col.owner_id != owner:
                raise LookupError("资料不存在")
        else:
            description = data.new_collection or default_analysis(data)
            if data.folder_id:
                await repo.require_folder(owner, data.folder_id)
            col = await repo.create(description, owner, str(data.key))
            col.default_folder_id = data.folder_id
        jobs = [(await enqueue(repo, col.id, source)).job for source in data.sources]
        batch = ImportBatch(
            id=key,
            owner_id=owner,
            collection_id=col.id,
            signature=signature,
            sources=jobs,
            filenames=data.filenames,
            created=int(time.time()),
        )
        await repo.insert_once(batch)
        return BatchReceipt.model_validate(batch)


async def state(owner: str, key: str) -> BatchState:
    async with repository() as repo:
        batch = await repo.require(ImportBatch, key)
        if batch.owner_id != owner:
            raise LookupError("回执不存在")
        cid = batch.collection_id
        sources = [s for s in await source_status(cid) if s.job in batch.sources]
        # Collection contents may grow after a batch; expose its source progress separately.
        materials = await repo.members(cid)
        return BatchState(
            **BatchReceipt.model_validate(batch).model_dump(),
            source_states=sources,
            materials=materials,
        )


async def queue(owner: str, focus: str | None, offset: int, limit: int) -> QueuePage:
    return await import_queue.page(owner, focus, offset, limit)
