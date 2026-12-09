import time
from sqlalchemy import func
from sqlmodel import select
from src.models.accounts import OpsEvent, ProviderUsage, SupportTicket
from src.domain.account import TicketView, MeterTotal
from src.repositories.collection_repo import sessions


async def tickets(owner: str | None) -> list[TicketView]:
    stmt = select(SupportTicket).order_by(SupportTicket.created.desc()).limit(100)
    if owner is not None:
        stmt = stmt.where(SupportTicket.owner_id == owner)
    async with sessions() as db:
        return [TicketView.model_validate(t) for t in await db.scalars(stmt)]


async def create_ticket(owner: str, text: str) -> TicketView:
    async with sessions.begin() as db:
        row = SupportTicket(owner_id=owner, subject=text, created=int(time.time()))
        db.add(row)
        return TicketView.model_validate(row)


async def respond(actor: str, ticket: str, text: str) -> bool:
    async with sessions.begin() as db:
        row = await db.get(SupportTicket, ticket, with_for_update=True)
        if not row:
            return False
        row.reply = text
        db.add(
            OpsEvent(
                actor_id=actor,
                target=ticket,
                action="support_reply",
                created=int(time.time()),
            )
        )
        return True


async def begin_usage(scene: str, model: str) -> str:
    async with sessions.begin() as db:
        row = ProviderUsage(scene=scene, model=model, started=int(time.time()))
        db.add(row)
        return row.id


async def finish_usage(
    key: str, elapsed: int, status: str, inputs: int | None, outputs: int | None
):
    async with sessions.begin() as db:
        row = await db.get(ProviderUsage, key)
        row.elapsed_ms, row.status, row.input_tokens, row.output_tokens = (
            elapsed,
            status,
            inputs,
            outputs,
        )


async def totals() -> list[MeterTotal]:
    async with sessions() as db:
        rows = await db.execute(
            select(
                ProviderUsage.scene,
                ProviderUsage.model,
                func.count(),
                func.count().filter(ProviderUsage.status == "ok"),
                func.count(ProviderUsage.input_tokens),
                func.coalesce(func.sum(ProviderUsage.input_tokens), 0),
                func.coalesce(func.sum(ProviderUsage.output_tokens), 0),
            )
            .where(ProviderUsage.started >= int(time.time()) // 86400 * 86400)
            .group_by(ProviderUsage.scene, ProviderUsage.model)
            .order_by(ProviderUsage.scene)
        )
        return [
            MeterTotal(
                scene=s,
                model=m,
                calls=c,
                complete=ok,
                measured=n,
                input_tokens=i,
                output_tokens=o,
            )
            for s, m, c, ok, n, i, o in rows
        ]
