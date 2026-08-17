from __future__ import annotations

from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class Database:
    """Owns one Postgres engine + session factory. session() commits on success, rolls back on error."""

    def __init__(self, database_url: str):
        self.engine: AsyncEngine = create_async_engine(database_url, future=True, pool_pre_ping=True)
        self._session_factory = async_sessionmaker(bind=self.engine, expire_on_commit=False, future=True)

    async def dispose(self) -> None:
        await self.engine.dispose()

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        session = self._session_factory()
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


_db: Database | None = None


def init_db(database_url: str) -> Database:
    """Called once per service startup, and once per test (an asyncpg pool is bound to its creating event loop)."""
    global _db
    _db = Database(database_url)
    return _db


def get_db() -> Database:
    if _db is None:
        raise RuntimeError("Database not initialized; call init_db() first")
    return _db


def session_scope() -> AbstractAsyncContextManager[AsyncSession]:
    """Shortcut so call sites don't need to thread a Database instance through every function signature."""
    return get_db().session()
