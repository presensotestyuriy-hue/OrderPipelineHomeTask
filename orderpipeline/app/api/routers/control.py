from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from orderpipeline.app.config import get_settings
from orderpipeline.common.errors import InvalidRequestError
from orderpipeline.common.response import SuccessResponse

router = APIRouter(prefix="/api/control", tags=["control"])


class RateRequest(BaseModel):
    orders_per_second: float = Field(ge=0, le=500)


class RushRequest(BaseModel):
    rate: float = Field(default=20.0, ge=1, le=500)
    duration_seconds: float = Field(default=60.0, ge=1, le=600)


@router.get("/status")
async def status(request: Request):
    return SuccessResponse.ok(request.app.state.load_gen.status())


@router.post("/start")
async def start_automatic(request: Request):
    request.app.state.load_gen.start_automatic()
    return SuccessResponse.ok(request.app.state.load_gen.status())


@router.post("/pause")
async def pause_automatic(request: Request):
    """stops generation and processing - back to a fully manual demo"""
    request.app.state.load_gen.pause()
    return SuccessResponse.ok(request.app.state.load_gen.status())


@router.post("/rate")
async def set_rate(req: RateRequest, request: Request):
    request.app.state.load_gen.set_rate(req.orders_per_second)
    return SuccessResponse.ok(request.app.state.load_gen.status())


@router.post("/rush")
async def start_rush(req: RushRequest, request: Request):
    request.app.state.load_gen.start_rush(req.rate, req.duration_seconds)
    return SuccessResponse.ok(request.app.state.load_gen.status())


@router.post("/rush/stop")
async def stop_rush(request: Request):
    request.app.state.load_gen.stop_rush()
    return SuccessResponse.ok(request.app.state.load_gen.status())


@router.post("/chaos/{system}/toggle")
async def toggle_chaos(system: str, request: Request):
    if system not in ("restaurant", "courier"):
        raise InvalidRequestError("system must be 'restaurant' or 'courier'")
    http_client = request.app.state.http_client
    downstream_simulator_url = get_settings().downstream_simulator_url
    try:
        resp = await http_client.post(f"{downstream_simulator_url}/admin/{system}/toggle", timeout=5.0)
        return JSONResponse(status_code=resp.status_code, content=resp.json())
    except Exception as exc:
        body = SuccessResponse.fail("downstream_simulator_unreachable", str(exc)).model_dump()
        return JSONResponse(status_code=502, content=body)
