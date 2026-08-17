from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from orderpipeline.common.models import Order, OrderEvent


async def try_transition(
    session: AsyncSession,
    order_id: uuid.UUID,
    from_status: str,
    to_status: str,
    *,
    reason: str | None = None,
    courier_id: str | None = None,
) -> bool:
    """Applies the transition only if the order is still at from_status - a stale/duplicate call becomes a safe no-op."""
    order = await session.get(Order, order_id, with_for_update=True)
    if order is None or order.status != from_status:
        return False
    order.status = to_status
    order.version += 1
    order.updated_at = datetime.now(timezone.utc)
    if reason is not None:
        order.failure_reason = reason
    if courier_id is not None:
        order.courier_id = courier_id
    session.add(OrderEvent(order_id=order_id, from_status=from_status, to_status=to_status, note=reason))
    return True
