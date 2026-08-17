from __future__ import annotations

import asyncio
import random
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from orderpipeline.app.domain import pipeline
from orderpipeline.app.domain.schemas import OrderCreateRequest
from orderpipeline.app.domain.state import PipelineState
from orderpipeline.common.db import session_scope
from orderpipeline.common.errors import OrderNotAdvanceableError, OrderNotCancellableError, OrderNotFoundError
from orderpipeline.common.models import Order, OrderEvent
from orderpipeline.common.state_machine import ALL_STATUSES, CANCELLABLE_FROM, TERMINAL_STATUSES

RESTAURANT_POOL = [f"restaurant-{i}" for i in range(1, 6)]


async def ingest_order(state: PipelineState, payload: OrderCreateRequest) -> tuple[Order, bool]:
    """Creates the order (idempotent on client_order_id) and, if new, hands it to the pipeline."""
    async with session_scope() as session:
        order, created = await _insert_order(session, payload)

    if created:
        state.record_new(order.status)
        await state.queue.put((order.id, order.status))
        await state.broadcaster.broadcast(
            {
                "type": "order_created",
                "order_id": str(order.id),
                "status": order.status,
                "customer_name": order.customer_name,
            }
        )
    return order, created


async def _insert_order(session: AsyncSession, payload: OrderCreateRequest) -> tuple[Order, bool]:
    client_order_id = payload.client_order_id or str(uuid.uuid4())
    restaurant_id = payload.restaurant_id or random.choice(RESTAURANT_POOL)
    total_amount = sum((item.quantity * item.unit_price for item in payload.items), Decimal("0"))

    # ON CONFLICT DO NOTHING ... RETURNING is atomic - no read-then-write
    # race between two requests carrying the same client_order_id
    stmt = (
        pg_insert(Order)
        .values(
            client_order_id=client_order_id,
            customer_name=payload.customer_name,
            restaurant_id=restaurant_id,
            items=[item.model_dump(mode="json") for item in payload.items],
            total_amount=total_amount,
            status="placed",
        )
        .on_conflict_do_nothing(index_elements=["client_order_id"])
        .returning(Order.id)
    )
    result = await session.execute(stmt)
    inserted_id = result.scalar_one_or_none()

    if inserted_id is None:
        existing = await session.execute(select(Order).where(Order.client_order_id == client_order_id))
        return existing.scalar_one(), False

    session.add(OrderEvent(order_id=inserted_id, from_status=None, to_status="placed"))
    await session.flush()
    order = await session.get(Order, inserted_id)
    return order, True


async def get_order(session: AsyncSession, order_id: uuid.UUID) -> Order:
    order = await session.get(Order, order_id)
    if order is None:
        raise OrderNotFoundError(f"Order {order_id} does not exist")
    return order


async def list_orders(session: AsyncSession, status: str | None, limit: int) -> list[Order]:
    stmt = select(Order).order_by(Order.created_at.desc()).limit(limit)
    if status is not None:
        stmt = stmt.where(Order.status == status)
    result = await session.execute(stmt)
    return list(result.scalars())


async def list_board(limit_per_status: int = 6) -> dict[str, list[Order]]:
    async with session_scope() as session:
        board: dict[str, list[Order]] = {}
        for status in ALL_STATUSES:
            stmt = (
                select(Order).where(Order.status == status).order_by(Order.created_at.desc()).limit(limit_per_status)
            )
            board[status] = list((await session.execute(stmt)).scalars())
        return board


async def cancel_order(session: AsyncSession, order_id: uuid.UUID) -> tuple[Order, str]:
    """Customer-style cancel - only allowed before the kitchen has started (see CANCELLABLE_FROM)."""
    order = await session.get(Order, order_id, with_for_update=True)
    if order is None:
        raise OrderNotFoundError(f"Order {order_id} does not exist")
    if order.status not in CANCELLABLE_FROM:
        raise OrderNotCancellableError(f"Order {order_id} is '{order.status}', cannot be cancelled")
    from_status = order.status
    order.status = "cancelled"
    order.version += 1
    order.updated_at = datetime.now(timezone.utc)
    session.add(OrderEvent(order_id=order_id, from_status=from_status, to_status="cancelled"))
    return order, from_status


async def trigger_advance(state: PipelineState, order_id: uuid.UUID) -> Order:
    """Operator "Next" click - runs advance_order in the background and returns immediately."""
    async with session_scope() as session:
        order = await get_order(session, order_id)
        if order.status in TERMINAL_STATUSES:
            raise OrderNotAdvanceableError(f"Order {order_id} is '{order.status}', nothing left to advance")
        from_status = order.status

    asyncio.create_task(pipeline.advance_order(state, order_id, from_status))
    return order


async def decline_order(state: PipelineState, order_id: uuid.UUID) -> Order:
    """Operator "Decline" - cancels from any non-terminal stage, unlike the customer-facing cancel."""
    async with session_scope() as session:
        order = await session.get(Order, order_id, with_for_update=True)
        if order is None:
            raise OrderNotFoundError(f"Order {order_id} does not exist")
        if order.status in TERMINAL_STATUSES:
            raise OrderNotAdvanceableError(f"Order {order_id} is already '{order.status}'")
        from_status = order.status
        order.status = "cancelled"
        order.version += 1
        order.updated_at = datetime.now(timezone.utc)
        session.add(
            OrderEvent(order_id=order_id, from_status=from_status, to_status="cancelled", note="declined by operator")
        )

    state.record_transition(from_status, "cancelled")
    await state.broadcaster.broadcast(
        {
            "type": "order_updated",
            "order_id": str(order_id),
            "status": "cancelled",
            "reason": "declined by operator",
            "customer_name": order.customer_name,
        }
    )
    return order
