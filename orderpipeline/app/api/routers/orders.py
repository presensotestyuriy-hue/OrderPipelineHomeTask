from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from orderpipeline.app.api.schemas import serialize_order
from orderpipeline.app.domain import orders_service
from orderpipeline.app.domain.schemas import OrderCreateRequest
from orderpipeline.app.infrastructure.catalog import random_order_payload
from orderpipeline.common.db import session_scope
from orderpipeline.common.errors import InvalidRequestError
from orderpipeline.common.response import SuccessResponse
from orderpipeline.common.state_machine import ALL_STATUSES

router = APIRouter(prefix="/api", tags=["orders"])


def _parse_uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise InvalidRequestError("Order id must be a UUID") from None


@router.post("/orders")
async def create_order(payload: OrderCreateRequest, request: Request):
    order, created = await orders_service.ingest_order(request.app.state.pipeline, payload)
    body = SuccessResponse.ok(serialize_order(order)).model_dump()
    return JSONResponse(status_code=201 if created else 200, content=body)


@router.post("/orders/demo")
async def place_demo_order(request: Request):
    payload = OrderCreateRequest(**random_order_payload())
    order, _created = await orders_service.ingest_order(request.app.state.pipeline, payload)
    body = SuccessResponse.ok(serialize_order(order)).model_dump()
    return JSONResponse(status_code=201, content=body)


@router.get("/orders/board")
async def board(limit: int = Query(default=6, ge=1, le=20)):
    by_status = await orders_service.list_board(limit)
    return SuccessResponse.ok({status: [serialize_order(o) for o in orders] for status, orders in by_status.items()})


@router.get("/orders/{order_id}")
async def get_order(order_id: str):
    order_uuid = _parse_uuid(order_id)
    async with session_scope() as session:
        order = await orders_service.get_order(session, order_uuid)
    return SuccessResponse.ok(serialize_order(order))


@router.get("/orders")
async def list_orders(status: str | None = Query(default=None), limit: int = Query(default=50, ge=1, le=200)):
    if status is not None and status not in ALL_STATUSES:
        raise InvalidRequestError(f"Unknown status '{status}'")
    async with session_scope() as session:
        orders = await orders_service.list_orders(session, status, limit)
    return SuccessResponse.ok([serialize_order(o) for o in orders])


@router.post("/orders/{order_id}/cancel")
async def cancel_order(order_id: str):
    order_uuid = _parse_uuid(order_id)
    async with session_scope() as session:
        order, _from_status = await orders_service.cancel_order(session, order_uuid)
    return SuccessResponse.ok(serialize_order(order))


@router.post("/orders/{order_id}/advance")
async def advance_order(order_id: str, request: Request):
    order_uuid = _parse_uuid(order_id)
    order = await orders_service.trigger_advance(request.app.state.pipeline, order_uuid)
    body = SuccessResponse.ok(serialize_order(order)).model_dump()
    return JSONResponse(status_code=202, content=body)


@router.post("/orders/{order_id}/decline")
async def decline_order(order_id: str, request: Request):
    order_uuid = _parse_uuid(order_id)
    order = await orders_service.decline_order(request.app.state.pipeline, order_uuid)
    return SuccessResponse.ok(serialize_order(order))
