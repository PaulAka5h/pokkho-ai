"""Read-only engine for the precedents DB (role prec_reader only)."""

from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from app.database import asyncpg_url

READER = "prec_reader"


def create_precedents_engine(database_url: str) -> AsyncEngine:
    url = asyncpg_url(database_url)
    if url.drivername != "postgresql+asyncpg" or url.username != READER:
        raise ValueError("PRECEDENTS_DATABASE_URL must use postgresql+asyncpg as prec_reader")
    # Small pool, short waits: precedents are optional; a slow DB must never hold up an analysis.
    return create_async_engine(url, pool_pre_ping=True, pool_size=2, max_overflow=0, pool_timeout=5,
                               connect_args={"command_timeout": 10})


def precedents_factory(settings) -> tuple[AsyncEngine | None, async_sessionmaker | None]:
    """(engine, session factory) when the flag is on and the URL is set, else (None, None)."""
    if not settings.precedents_enabled or not settings.precedents_database_url:
        return None, None
    engine = create_precedents_engine(settings.precedents_database_url)
    return engine, async_sessionmaker(engine, expire_on_commit=False)
