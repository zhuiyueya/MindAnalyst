from functools import lru_cache
from src.adapters.llm.collection_model import CollectionModel, ModelAttempt
from src.core.config import settings
from src.repositories import operations as repo
from src.services.accounts import limit
from src.domain.account import TicketView, Principal, MeterTotal


@lru_cache
def collection_model() -> CollectionModel:
    return CollectionModel(before=before_call, after=after_call)


async def before_call(scene: str, model: str) -> str:
    await limit("platform-model-requests", settings.PLATFORM_DAILY_MODEL_CALLS, 86400)
    return await repo.begin_usage(scene, model)


async def after_call(attempt: ModelAttempt):
    await repo.finish_usage(
        attempt.key,
        attempt.elapsed_ms,
        attempt.status,
        attempt.input_tokens,
        attempt.output_tokens,
    )


async def feedback(user: Principal, text: str) -> TicketView:
    await limit("support:" + user.id, settings.DAILY_SUPPORT_LIMIT, 86400)
    return await repo.create_ticket(user.id, text.strip())


async def tickets(owner: str | None) -> list[TicketView]:
    return await repo.tickets(owner)


async def reply(actor: Principal, key: str, text: str) -> bool:
    return await repo.respond(actor.id, key, text.strip())


async def totals() -> list[MeterTotal]:
    return await repo.totals()
