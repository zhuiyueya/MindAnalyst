"""Assign the isolated pre-account library to a verified local account."""

import argparse
import asyncio

from sqlalchemy import update
from sqlmodel import select
from src.models.accounts import Account
from src.models.collections import Collection
from src.repositories.collection_repo import sessions


async def transfer(email: str):
    async with sessions.begin() as db:
        user = await db.scalar(
            select(Account).where(Account.email == email.strip().lower())
        )
        if not user:
            raise SystemExit("请先使用该邮箱完成登录")
        result = await db.execute(
            update(Collection)
            .where(Collection.owner_id == "legacy-archive")
            .values(owner_id=user.id)
        )
        print(f"已迁移 {result.rowcount} 份资料（含附属作者资料）")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("verified_email")
    asyncio.run(transfer(parser.parse_args().verified_email))
