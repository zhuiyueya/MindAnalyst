"""Bootstrap an empty PostgreSQL database to the legacy foundation, then upgrade."""

import asyncio

from alembic import command
from alembic.config import Config
from sqlalchemy import text, inspect
from src.database.db import engine
from src.models import models


def base(connection):
    names = set(inspect(connection).get_table_names())
    if "alembic_version" in names:
        return False
    if names:
        raise RuntimeError("已有无版本记录的表，请先核对数据库迁移版本")
    connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    # The original project's first revision altered tables created by SQLModel.
    # Reproduce that foundation through its category-fields revision.
    models.SQLModel.metadata.create_all(
        connection,
        tables=[
            cls.__table__
            for cls in (
                models.Author,
                models.ContentItem,
                models.Segment,
                models.Summary,
                models.AuthorReport,
                models.LLMCallLog,
            )
        ],
    )
    connection.execute(
        text("CREATE TABLE alembic_version (version_num varchar(64) primary key)")
    )
    connection.execute(
        text("INSERT INTO alembic_version VALUES ('20250202_add_category_fields')")
    )


async def bootstrap():
    async with engine.begin() as db:
        await db.run_sync(base)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(bootstrap())
    command.upgrade(Config("alembic.ini"), "head")
