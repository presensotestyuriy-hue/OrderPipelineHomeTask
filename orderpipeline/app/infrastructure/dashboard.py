from __future__ import annotations

import asyncio
import logging
import time

import httpx
from sqlalchemy import select

from orderpipeline.app.domain.state import PipelineState
from orderpipeline.app.infrastructure.broadcaster import Broadcaster
from orderpipeline.common.db import session_scope
from orderpipeline.common.models import Order, OrderEvent
from orderpipeline.common.resources import process_usage

logger = logging.getLogger(__name__)


async def get_downstream_health(http_client: httpx.AsyncClient, downstream_simulator_url: str) -> dict:
    start = time.monotonic()
    try:
        resp = await http_client.get(f"{downstream_simulator_url}/health", timeout=2.0)
        latency_ms = round((time.monotonic() - start) * 1000, 1)
        return {"reachable": True, "latency_ms": latency_ms, **resp.json()}
    except Exception:
        return {"reachable": False, "status": "down"}


async def get_recent_events(limit: int = 30) -> list[dict]:
    async with session_scope() as session:
        stmt = (
            select(OrderEvent, Order.customer_name)
            .join(Order, Order.id == OrderEvent.order_id)
            .order_by(OrderEvent.created_at.desc())
            .limit(limit)
        )
        rows = (await session.execute(stmt)).all()
    return [
        {
            "order_id": str(event.order_id),
            "customer_name": customer_name,
            "from_status": event.from_status,
            "to_status": event.to_status,
            "note": event.note,
            "created_at": event.created_at.isoformat(),
        }
        for event, customer_name in rows
    ]


async def get_resources(http_client: httpx.AsyncClient, downstream_simulator_url: str, downstream: dict | None = None) -> dict:
    downstream = downstream if downstream is not None else await get_downstream_health(http_client, downstream_simulator_url)
    return {"app": process_usage(), "downstream_simulator": downstream.get("resources")}


async def build_snapshot(state: PipelineState, http_client: httpx.AsyncClient, downstream_simulator_url: str) -> dict:
    downstream = await get_downstream_health(http_client, downstream_simulator_url)
    return {
        "status_counts": dict(state.status_counts),
        "totals": dict(state.totals),
        "recent_events": await get_recent_events(),
        "downstream": downstream,
        "resources": await get_resources(http_client, downstream_simulator_url, downstream),
        "queue_depth": state.queue.qsize(),
    }


async def stats_loop(state: PipelineState, broadcaster: Broadcaster) -> None:
    """Broadcasts the live funnel + throughput once a second - all in-memory reads, no DB/network calls."""
    last_totals = dict(state.totals)
    last_ts = time.monotonic()
    while True:
        await asyncio.sleep(1)
        now = time.monotonic()
        dt = max(now - last_ts, 0.001)
        rates = {
            key: round((state.totals.get(key, 0) - last_totals.get(key, 0)) / dt, 2)
            for key in ("ingested_total", "delivered_total", "failed_total", "cancelled_total")
        }
        await broadcaster.broadcast(
            {
                "type": "stats",
                "status_counts": dict(state.status_counts),
                "totals": dict(state.totals),
                "rates": rates,
                "queue_depth": state.queue.qsize(),
            }
        )
        last_totals, last_ts = dict(state.totals), now


async def downstream_health_loop(
    broadcaster: Broadcaster, http_client: httpx.AsyncClient, downstream_simulator_url: str
) -> None:
    while True:
        downstream = await get_downstream_health(http_client, downstream_simulator_url)
        resources = await get_resources(http_client, downstream_simulator_url, downstream)
        await broadcaster.broadcast({"type": "system_health", "downstream": downstream, "resources": resources})
        await asyncio.sleep(3)
