from __future__ import annotations

import asyncio
import logging
import random
import time
from dataclasses import dataclass
from typing import Awaitable, Callable

from orderpipeline.app.infrastructure.catalog import random_order_payload

logger = logging.getLogger(__name__)

MAX_CONCURRENCY = 100


@dataclass
class LoadGeneratorState:
    """Controls generation (effective_rate) and processing (processing_enabled) independently, so a
    rush's backlog keeps draining after its own timer ends. Starts fully paused."""

    base_rate: float = 0.0
    rush_rate: float = 0.0
    rush_until: float = 0.0
    processing_enabled: bool = False
    sent_total: int = 0
    error_total: int = 0

    @property
    def effective_rate(self) -> float:
        if time.monotonic() < self.rush_until:
            return self.rush_rate
        return self.base_rate

    def start_automatic(self, rate: float = 2.0) -> None:
        self.processing_enabled = True
        self.base_rate = max(0.0, rate)

    def pause(self) -> None:
        self.processing_enabled = False
        self.base_rate = 0.0
        self.rush_until = 0.0

    def set_rate(self, rate: float) -> None:
        self.base_rate = max(0.0, rate)
        if self.base_rate > 0:
            self.processing_enabled = True

    def start_rush(self, rate: float, duration_s: float) -> None:
        self.processing_enabled = True
        self.rush_rate = max(0.0, rate)
        self.rush_until = time.monotonic() + duration_s

    def stop_rush(self) -> None:
        self.rush_until = 0.0

    def status(self) -> dict:
        return {
            "base_rate": self.base_rate,
            "rush_active": time.monotonic() < self.rush_until,
            "rush_rate": self.rush_rate,
            "rush_seconds_remaining": max(0.0, self.rush_until - time.monotonic()),
            "effective_rate": self.effective_rate,
            "processing_enabled": self.processing_enabled,
            "sent_total": self.sent_total,
            "error_total": self.error_total,
        }


async def run_load_generator(state: LoadGeneratorState, submit_order: Callable[[dict], Awaitable[None]]) -> None:
    """Generates orders at effective_rate via Poisson-spaced ticks, calling submit_order for each."""
    semaphore = asyncio.Semaphore(MAX_CONCURRENCY)

    async def _send_one() -> None:
        async with semaphore:
            try:
                await submit_order(random_order_payload())
                state.sent_total += 1
            except Exception:
                state.error_total += 1
                logger.warning("load generator: order submission failed", exc_info=True)

    while True:
        rate = state.effective_rate
        if rate <= 0:
            await asyncio.sleep(0.5)
            continue
        # Poisson inter-arrival times give bursty-but-averages-out traffic,
        # closer to real order flow than a fixed-interval metronome
        await asyncio.sleep(random.expovariate(rate))
        asyncio.create_task(_send_one())
