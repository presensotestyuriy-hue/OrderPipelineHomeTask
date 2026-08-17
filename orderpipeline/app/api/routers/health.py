from __future__ import annotations

from fastapi import APIRouter, Request
from sqlalchemy import text

from orderpipeline.app.config import get_settings
from orderpipeline.app.infrastructure.dashboard import get_downstream_health, get_resources
from orderpipeline.common.db import session_scope
from orderpipeline.common.response import SuccessResponse

router = APIRouter()


async def _db_ok() -> bool:
    try:
        async with session_scope() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@router.get("/health")
async def health():
    """Liveness probe - deliberately skips the downstream simulator so its flakiness can't fail this check."""
    db_ok = await _db_ok()
    return {"status": "ok" if db_ok else "error", "database": db_ok}


@router.get("/api/system/health")
async def system_health(request: Request):
    http_client = request.app.state.http_client
    downstream_simulator_url = get_settings().downstream_simulator_url
    downstream = await get_downstream_health(http_client, downstream_simulator_url)
    return SuccessResponse.ok(
        {
            "database": await _db_ok(),
            "queue_depth": request.app.state.pipeline.queue.qsize(),
            "downstream": downstream,
            "resources": await get_resources(http_client, downstream_simulator_url, downstream),
        }
    )
