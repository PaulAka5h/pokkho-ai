"""Alembic environment for the precedents database (separate Neon project).

Only PRECEDENTS_ALEMBIC_DATABASE_URL (role prec_owner) is used; the app database's
variables are never read here, and the run refuses to touch a database that holds the
app schema (public.legal_chunks or public.cases).
"""

import asyncio
import os
from logging.config import fileConfig
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import pool, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context
from app.database import asyncpg_url

config = context.config
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

VARIABLE = "PRECEDENTS_ALEMBIC_DATABASE_URL"
VERSION_TABLE = "precedents_alembic_version"


def get_database_url(*, offline: bool) -> str:
    url = os.getenv(VARIABLE)
    if url:
        return url
    if offline:
        return "postgresql+asyncpg://"
    raise RuntimeError(f"{VARIABLE} is required (backend/.env); see deploy/neon_precedents_setup.md")


def run_migrations_offline() -> None:
    context.configure(
        url=get_database_url(offline=True),
        target_metadata=None,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        version_table=VERSION_TABLE,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=None, version_table=VERSION_TABLE)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    url = asyncpg_url(get_database_url(offline=False))
    if url.username != "prec_owner":
        raise RuntimeError(f"{VARIABLE} must connect as prec_owner, not {url.username!r}")
    config.set_main_option("sqlalchemy.url", url.render_as_string(hide_password=False).replace("%", "%%"))
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}), prefix="sqlalchemy.", poolclass=pool.NullPool
    )
    async with connectable.connect() as connection:
        app_schema = await connection.scalar(
            text("SELECT coalesce(to_regclass('public.legal_chunks'), to_regclass('public.cases'))::text")
        )
        if app_schema is not None:
            raise RuntimeError("This is the app database, not the precedents database: refusing to migrate")
        await connection.commit()
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_async_migrations())
