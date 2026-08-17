from __future__ import annotations

import asyncio
import logging

from sqlalchemy import select

from orderpipeline.app.domain.pipeline import advance_order
from orderpipeline.app.domain.state import PipelineState
from orderpipeline.app.infrastructure.load_generator import LoadGeneratorState
from orderpipeline.common.db import session_scope
from orderpipeline.common.models import Order
from orderpipeline.common.state_machine import TERMINAL_STATUSES

logger = logging.getLogger(__name__)

MAX_UNEXPECTED_RETRIES = 3


async def recover_in_flight_orders(state: PipelineState) -> int:
    """Re-enqueues every non-terminal order on startup - Postgres, not the queue, is the source of truth for what's unfinished."""
    async with session_scope() as session:
        rows = (
            await session.execute(select(Order.id, Order.status).where(Order.status.notin_(TERMINAL_STATUSES)))
        ).all()
    for order_id, status in rows:
        await state.queue.put((order_id, status))
        state.status_counts[status] = state.status_counts.get(status, 0) + 1
    return len(rows)


async def worker_loop(state: PipelineState, load_gen: LoadGeneratorState, name: str) -> None:
    """Drains the queue only while load_gen.processing_enabled is on, so manual "Next" clicks never race an always-on worker."""
    failure_counts: dict[str, int] = {}
    while True:
        if not load_gen.processing_enabled:
            await asyncio.sleep(0.5)
            continue
        try:
            order_id, from_status = await asyncio.wait_for(state.queue.get(), timeout=0.5)
        except asyncio.TimeoutError:
            continue
        if not load_gen.processing_enabled:
            # paused between queue.get() returning and this check - re-queue instead of processing
            await state.queue.put((order_id, from_status))
            state.queue.task_done()
            continue
        key = f"{order_id}:{from_status}"
        try:
            await advance_order(state, order_id, from_status)
            failure_counts.pop(key, None)
        except Exception:
            logger.exception("%s: unexpected error advancing order %s", name, order_id)
            attempts = failure_counts.get(key, 0) + 1
            failure_counts[key] = attempts
            if attempts < MAX_UNEXPECTED_RETRIES:
                await asyncio.sleep(2)
                await state.queue.put((order_id, from_status))
            else:
                logger.error("%s: giving up on order %s after repeated unexpected errors", name, order_id)
        finally:
            state.queue.task_done()
