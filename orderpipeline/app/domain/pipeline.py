from __future__ import annotations

import asyncio
import logging
import random
import uuid
from typing import Awaitable, Callable

import httpx

from orderpipeline.app.domain.state import PipelineState
from orderpipeline.common.db import session_scope
from orderpipeline.common.models import Order
from orderpipeline.common.state_machine import NEXT_STATUS, TERMINAL_STATUSES
from orderpipeline.common.transitions import try_transition

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 8
BASE_BACKOFF_S = 0.5
MAX_BACKOFF_S = 8.0

Action = Callable[[str], Awaitable[dict]]


def _actions(downstream) -> dict[str, tuple[str, Action]]:
    return {
        "placed": ("restaurant_accept", downstream.restaurant_accept),
        "preparing": ("restaurant_prepare", downstream.restaurant_prepare),
        "ready": ("courier_dispatch", downstream.courier_dispatch),
        "out_for_delivery": ("courier_deliver", downstream.courier_deliver),
    }


async def advance_order(state: PipelineState, order_id: uuid.UUID, from_status: str) -> None:
    """Moves an order one stage forward from from_status, or no-ops if it already moved past it."""
    async with session_scope() as session:
        order = await session.get(Order, order_id)
        if order is None or order.status != from_status or order.status in TERMINAL_STATUSES:
            return
        customer_name = order.customer_name

    actions = _actions(state.downstream)
    action = actions.get(from_status)
    downstream_result: dict = {}
    if action is not None:
        action_name, call = action
        result = await _call_with_retry(str(order_id), action_name, call)
        if result is None:
            await _finish(
                state,
                order_id,
                from_status,
                "failed",
                reason=f"{action_name} failed after {MAX_ATTEMPTS} attempts",
                customer_name=customer_name,
            )
            return
        downstream_result = result

    to_status = NEXT_STATUS[from_status]
    applied = await _finish(
        state, order_id, from_status, to_status, courier_id=downstream_result.get("courier_id"), customer_name=customer_name
    )
    if applied and to_status not in TERMINAL_STATUSES:
        await state.queue.put((order_id, to_status))


async def _call_with_retry(order_id: str, action_name: str, call: Action) -> dict | None:
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return await call(order_id)
        except (httpx.HTTPStatusError, httpx.RequestError) as exc:
            logger.warning(
                "order %s: %s attempt %d/%d failed: %s", order_id, action_name, attempt, MAX_ATTEMPTS, exc
            )
            if attempt == MAX_ATTEMPTS:
                return None
            backoff = min(BASE_BACKOFF_S * (2 ** (attempt - 1)), MAX_BACKOFF_S)
            await asyncio.sleep(backoff * (0.5 + random.random()))
    return None


async def _finish(
    state: PipelineState,
    order_id: uuid.UUID,
    from_status: str,
    to_status: str,
    *,
    reason: str | None = None,
    courier_id: str | None = None,
    customer_name: str | None = None,
) -> bool:
    async with session_scope() as session:
        applied = await try_transition(session, order_id, from_status, to_status, reason=reason, courier_id=courier_id)
    if applied:
        state.record_transition(from_status, to_status)
        await state.broadcaster.broadcast(
            {
                "type": "order_updated",
                "order_id": str(order_id),
                "status": to_status,
                "reason": reason,
                "customer_name": customer_name,
            }
        )
    return applied
