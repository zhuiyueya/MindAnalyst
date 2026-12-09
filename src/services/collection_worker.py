import asyncio
import logging
from sqlalchemy.orm.attributes import flag_modified
from src.core.config import settings
from src.models.collections import Collection, SourceImport, VideoAnalysis
from src.repositories.collection_repo import repository
from src.services.collection_analysis import error_label, process_video
from src.services.collection_service import publish_report
from src.services.library_lifecycle import clean_objects
from src.services.uploads import sweep

log = logging.getLogger(__name__)


async def work_once() -> bool:
    from src.services.collection_sources import process_source

    for model, field, states, handler in (
        (VideoAnalysis, VideoAnalysis.status, ("queued", "running"), process_video),
        (SourceImport, SourceImport.status, ("queued", "running"), process_source),
        (Collection, Collection.report_status, ("pending", "running"), publish_report),
    ):
        async with repository() as repo:
            row = await repo.claim(model, field, states)
            if row is None:
                continue
            async with repository() as status:
                running = await status.require(model, row.id)
                setattr(running, field.key, "running")
            try:
                async with repo.savepoint():
                    await handler(repo, row)
                    # Completion must be written even if the original value was already "waiting".
                    flag_modified(row, field.key)
            except Exception as exc:
                row = await repo.require(model, running.id)
                reason = error_label(exc)
                log.warning(
                    "Collection job %s %s failed: %s", model.__name__, row.id, reason
                )
                setattr(
                    row,
                    field.key,
                    "failed" if model != Collection else "failed: " + reason,
                )
                if model == VideoAnalysis:
                    row.issues = [reason]
                    for cid in await repo.affected(row.id):
                        await repo.dirty(cid)
                elif model == SourceImport:
                    row.message = reason
            return True
    return False


async def worker():
    while True:
        try:
            await sweep()
            await clean_objects()
        except Exception:
            log.exception("Temporary media cleanup failed")
        try:
            if await work_once():
                continue
        except Exception:
            log.exception("Collection worker transaction failed")
        await asyncio.sleep(settings.COLLECTION_POLL_S)


async def run_pool():
    await asyncio.gather(*(worker() for _ in range(settings.COLLECTION_WORKERS)))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_pool())
