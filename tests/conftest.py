from __future__ import annotations

import os

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config as AlembicConfig
from dotenv import load_dotenv
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from orderpipeline.app.api.bootstrap import create_app
from orderpipeline.app.domain.state import PipelineState
from orderpipeline.app.infrastructure.broadcaster import Broadcaster
from orderpipeline.app.infrastructure.downstream_client import DownstreamClient
from orderpipeline.common.db import init_db

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

load_dotenv(os.path.join(PROJECT_ROOT, "tests", "tests.env"), override=False)

TABLES = ["order_events", "orders"]


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL environment variable is not set")
    return url


@pytest.fixture(scope="session", autouse=True)
def _migrated_database():
    alembic_cfg = AlembicConfig(os.path.join(PROJECT_ROOT, "alembic.ini"))
    alembic_cfg.set_main_option("script_location", os.path.join(PROJECT_ROOT, "migrations"))
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")
    yield


@pytest_asyncio.fixture(autouse=True)
async def _db(_migrated_database):
    # function-scoped: an asyncpg pool is bound to the event loop it was created on
    db = init_db(_database_url())
    yield db
    await db.dispose()


@pytest_asyncio.fixture(autouse=True)
async def _clean_tables(_db):
    async with _db.engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def pipeline_state() -> PipelineState:
    return PipelineState(downstream=DownstreamClient("http://unused"), broadcaster=Broadcaster())


@pytest_asyncio.fixture
async def app():
    return create_app()


@pytest_asyncio.fixture
async def client(app):
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
