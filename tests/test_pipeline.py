from __future__ import annotations

import uuid
from decimal import Decimal

import httpx

from orderpipeline.app.domain import pipeline as pipeline_module
from orderpipeline.common.db import session_scope
from orderpipeline.common.models import Order


class FakeDownstream:
    """Stands in for DownstreamClient - fails the first fail_times calls, then succeeds."""

    def __init__(self, *, fail_times: int = 0, courier_id: str | None = None):
        self.fail_times = fail_times
        self.calls = 0
        self.courier_id = courier_id

    async def _maybe_fail(self) -> None:
        self.calls += 1
        if self.calls <= self.fail_times:
            raise httpx.ConnectError("simulated downstream failure")

    async def restaurant_accept(self, order_id: str) -> dict:
        await self._maybe_fail()
        return {"accepted": True}

    async def restaurant_prepare(self, order_id: str) -> dict:
        await self._maybe_fail()
        return {"ready": True}

    async def courier_dispatch(self, order_id: str) -> dict:
        await self._maybe_fail()
        return {"courier_id": self.courier_id or "courier-1"}

    async def courier_deliver(self, order_id: str) -> dict:
        await self._maybe_fail()
        return {"delivered": True}


async def _create_order(status: str = "placed") -> uuid.UUID:
    async with session_scope() as session:
        order = Order(
            client_order_id=str(uuid.uuid4()),
            customer_name="Test Customer",
            restaurant_id="restaurant-1",
            items=[{"name": "Item", "quantity": 1, "unit_price": "1.00"}],
            total_amount=Decimal("1.00"),
            status=status,
        )
        session.add(order)
        await session.flush()
        order_id = order.id
    return order_id


async def _get_status(order_id: uuid.UUID) -> tuple[str, str | None]:
    async with session_scope() as session:
        order = await session.get(Order, order_id)
    return order.status, order.failure_reason


async def test_advance_moves_the_order_to_the_next_status(pipeline_state):
    order_id = await _create_order("placed")
    pipeline_state.downstream = FakeDownstream()

    await pipeline_module.advance_order(pipeline_state, order_id, "placed")

    status, _ = await _get_status(order_id)
    assert status == "confirmed"


async def test_advance_is_a_no_op_for_a_stale_duplicate_message(pipeline_state):
    # order already moved on to "preparing" by the time this stale "placed" message gets processed
    order_id = await _create_order("preparing")
    pipeline_state.downstream = FakeDownstream()

    await pipeline_module.advance_order(pipeline_state, order_id, "placed")

    status, _ = await _get_status(order_id)
    assert status == "preparing"


async def test_advance_retries_transient_failures_then_succeeds(pipeline_state, monkeypatch):
    monkeypatch.setattr(pipeline_module, "BASE_BACKOFF_S", 0.01)
    monkeypatch.setattr(pipeline_module, "MAX_BACKOFF_S", 0.02)

    order_id = await _create_order("placed")
    downstream = FakeDownstream(fail_times=2)
    pipeline_state.downstream = downstream

    await pipeline_module.advance_order(pipeline_state, order_id, "placed")

    status, _ = await _get_status(order_id)
    assert status == "confirmed"
    assert downstream.calls == 3


async def test_advance_marks_the_order_failed_after_exhausting_retries(pipeline_state, monkeypatch):
    monkeypatch.setattr(pipeline_module, "BASE_BACKOFF_S", 0.01)
    monkeypatch.setattr(pipeline_module, "MAX_BACKOFF_S", 0.01)

    order_id = await _create_order("placed")
    downstream = FakeDownstream(fail_times=999)
    pipeline_state.downstream = downstream

    await pipeline_module.advance_order(pipeline_state, order_id, "placed")

    status, reason = await _get_status(order_id)
    assert status == "failed"
    assert reason is not None
    assert downstream.calls == pipeline_module.MAX_ATTEMPTS


async def test_advance_records_the_courier_id_from_dispatch(pipeline_state):
    order_id = await _create_order("ready")
    pipeline_state.downstream = FakeDownstream(courier_id="courier-7")

    await pipeline_module.advance_order(pipeline_state, order_id, "ready")

    async with session_scope() as session:
        order = await session.get(Order, order_id)
    assert (order.status, order.courier_id) == ("out_for_delivery", "courier-7")


async def test_advance_of_a_cancelled_order_is_a_no_op(pipeline_state):
    order_id = await _create_order("cancelled")
    downstream = FakeDownstream()
    pipeline_state.downstream = downstream

    await pipeline_module.advance_order(pipeline_state, order_id, "placed")

    status, _ = await _get_status(order_id)
    assert status == "cancelled"
    assert downstream.calls == 0


async def test_advance_updates_live_status_counters(pipeline_state):
    order_id = await _create_order("placed")
    pipeline_state.downstream = FakeDownstream()
    pipeline_state.status_counts["placed"] = 1

    await pipeline_module.advance_order(pipeline_state, order_id, "placed")

    assert pipeline_state.status_counts["placed"] == 0
    assert pipeline_state.status_counts["confirmed"] == 1
    assert pipeline_state.totals["confirmed_total"] == 1
