from __future__ import annotations

import asyncio
import logging
import random
import time
from dataclasses import dataclass
from typing import Callable

logger = logging.getLogger(__name__)


class ChaosOutageError(Exception):
    """the simulated system is in a full outage window"""


class ChaosFailureError(Exception):
    """the simulated system took the request but failed it"""


@dataclass(frozen=True)
class ChaosConfig:
    """Plain data, built from Settings at startup - keeps this environment-agnostic and easy to test."""

    failure_rate: float
    min_latency_ms: int
    max_latency_ms: int


class ChaosEngine:
    """Simulates one flaky downstream system: random latency/failure per call, plus a manual-only outage toggle.
    Also caches results per (order_id, action) so a retried call doesn't repeat its side effect."""

    def __init__(self, config: ChaosConfig):
        self.config = config
        self._outage_until = 0.0
        self._cache: dict[tuple[str, str], dict] = {}
        # per-key lock so two concurrent calls for the same order+action can't both slip past the cache check
        self._locks: dict[tuple[str, str], asyncio.Lock] = {}
        self._locks_guard = asyncio.Lock()

    def is_in_outage(self) -> bool:
        return time.monotonic() < self._outage_until

    def toggle_outage(self) -> bool:
        """manual override for a demo - returns the new in_outage state"""
        if self.is_in_outage():
            self._outage_until = 0.0
            return False
        self._outage_until = float("inf")
        return True

    async def _lock_for(self, key: tuple[str, str]) -> asyncio.Lock:
        async with self._locks_guard:
            lock = self._locks.setdefault(key, asyncio.Lock())
            return lock

    async def call(self, order_id: str, action: str, make_result: Callable[[], dict]) -> dict:
        key = (order_id, action)
        lock = await self._lock_for(key)
        async with lock:
            cached = self._cache.get(key)
            if cached is not None:
                return cached

            if self.is_in_outage():
                raise ChaosOutageError(f"{action} is currently down")

            await asyncio.sleep(random.uniform(self.config.min_latency_ms, self.config.max_latency_ms) / 1000)

            if random.random() < self.config.failure_rate:
                raise ChaosFailureError(f"{action} request failed")

            result = make_result()
            self._cache[key] = result
            return result
