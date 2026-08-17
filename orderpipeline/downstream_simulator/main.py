from __future__ import annotations

import logging
import random

from fastapi import FastAPI, HTTPException

from orderpipeline.common.logging_setup import configure_logging
from orderpipeline.common.resources import process_usage
from orderpipeline.downstream_simulator.chaos import ChaosConfig, ChaosEngine, ChaosFailureError, ChaosOutageError
from orderpipeline.downstream_simulator.config import get_settings

configure_logging("downstream-sim")
logger = logging.getLogger(__name__)

COURIER_POOL_SIZE = 12

_settings = get_settings()
restaurant = ChaosEngine(
    ChaosConfig(_settings.restaurant_failure_rate, _settings.restaurant_min_latency_ms, _settings.restaurant_max_latency_ms)
)
courier = ChaosEngine(
    ChaosConfig(_settings.courier_failure_rate, _settings.courier_min_latency_ms, _settings.courier_max_latency_ms)
)

app = FastAPI(title="Downstream Simulator (restaurant + courier)")


async def _handle(engine: ChaosEngine, order_id: str, action: str, make_result) -> dict:
    try:
        return await engine.call(order_id, action, make_result)
    except ChaosOutageError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ChaosFailureError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/restaurants/{order_id}/accept")
async def restaurant_accept(order_id: str):
    return await _handle(restaurant, order_id, "accept", lambda: {"order_id": order_id, "accepted": True})


@app.post("/restaurants/{order_id}/prepare")
async def restaurant_prepare(order_id: str):
    return await _handle(restaurant, order_id, "prepare", lambda: {"order_id": order_id, "ready": True})


@app.post("/couriers/{order_id}/dispatch")
async def courier_dispatch(order_id: str):
    courier_id = f"courier-{random.randint(1, COURIER_POOL_SIZE)}"
    return await _handle(courier, order_id, "dispatch", lambda: {"order_id": order_id, "courier_id": courier_id})


@app.post("/couriers/{order_id}/deliver")
async def courier_deliver(order_id: str):
    return await _handle(courier, order_id, "deliver", lambda: {"order_id": order_id, "delivered": True})


@app.post("/admin/{system}/toggle")
async def toggle(system: str):
    engine = {"restaurant": restaurant, "courier": courier}.get(system)
    if engine is None:
        raise HTTPException(status_code=400, detail="system must be 'restaurant' or 'courier'")
    in_outage = engine.toggle_outage()
    logger.warning("%s manually %s", system, "broken" if in_outage else "restored")
    return {"system": system, "in_outage": in_outage}


@app.get("/health")
async def health():
    return {
        "status": "degraded" if (restaurant.is_in_outage() or courier.is_in_outage()) else "ok",
        "restaurant_in_outage": restaurant.is_in_outage(),
        "courier_in_outage": courier.is_in_outage(),
        "resources": process_usage(),
    }
