from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from orderpipeline.app.api.routers.control import router as control_router
from orderpipeline.app.api.routers.health import router as health_router
from orderpipeline.app.api.routers.orders import router as orders_router
from orderpipeline.app.api.routers.websocket import router as websocket_router
from orderpipeline.app.config import get_settings
from orderpipeline.app.domain import orders_service
from orderpipeline.app.domain.schemas import OrderCreateRequest
from orderpipeline.app.domain.state import PipelineState
from orderpipeline.app.infrastructure.broadcaster import Broadcaster
from orderpipeline.app.infrastructure.dashboard import downstream_health_loop, stats_loop
from orderpipeline.app.infrastructure.downstream_client import DownstreamClient
from orderpipeline.app.infrastructure.load_generator import LoadGeneratorState, run_load_generator
from orderpipeline.app.infrastructure.worker_pool import recover_in_flight_orders, worker_loop
from orderpipeline.common.db import init_db
from orderpipeline.common.errors import register_error_handlers
from orderpipeline.common.logging_setup import configure_logging

configure_logging("app")
logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings = get_settings()
        db = init_db(settings.database_url)

        pipeline_state = PipelineState(
            downstream=DownstreamClient(settings.downstream_simulator_url), broadcaster=Broadcaster()
        )
        load_gen_state = LoadGeneratorState(base_rate=settings.default_rate)

        app.state.pipeline = pipeline_state
        app.state.load_gen = load_gen_state
        app.state.http_client = httpx.AsyncClient(timeout=5.0)

        recovered = await recover_in_flight_orders(pipeline_state)
        if recovered:
            logger.info("recovered %d in-flight order(s) from postgres", recovered)

        async def submit_order(payload: dict) -> None:
            await orders_service.ingest_order(pipeline_state, OrderCreateRequest(**payload))

        tasks = [
            asyncio.create_task(worker_loop(pipeline_state, load_gen_state, f"worker-{i}"))
            for i in range(settings.worker_concurrency)
        ]
        tasks.append(asyncio.create_task(run_load_generator(load_gen_state, submit_order)))
        tasks.append(asyncio.create_task(stats_loop(pipeline_state, pipeline_state.broadcaster)))
        tasks.append(
            asyncio.create_task(
                downstream_health_loop(pipeline_state.broadcaster, app.state.http_client, settings.downstream_simulator_url)
            )
        )

        yield

        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await pipeline_state.downstream.aclose()
        await app.state.http_client.aclose()
        await db.dispose()

    app = FastAPI(title="Order Pipeline", lifespan=lifespan)
    register_error_handlers(app)

    app.include_router(orders_router)
    app.include_router(control_router)
    app.include_router(health_router)
    app.include_router(websocket_router)

    # mounted last so it only catches what the routers above didn't
    static_dir = os.path.join(os.path.dirname(__file__), "static")
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")

    return app
