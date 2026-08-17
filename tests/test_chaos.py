from __future__ import annotations

import asyncio
import time

import pytest

from orderpipeline.downstream_simulator.chaos import ChaosConfig, ChaosEngine, ChaosFailureError, ChaosOutageError


def _config(**overrides) -> ChaosConfig:
    base = dict(failure_rate=0.0, min_latency_ms=0, max_latency_ms=0)
    base.update(overrides)
    return ChaosConfig(**base)


async def test_retried_call_returns_cached_result_without_repeating_the_side_effect():
    engine = ChaosEngine(_config())
    calls = []

    def make_result():
        calls.append(1)
        return {"n": len(calls)}

    first = await engine.call("order-1", "accept", make_result)
    second = await engine.call("order-1", "accept", make_result)

    assert first == second
    assert len(calls) == 1


async def test_failure_rate_of_one_always_raises():
    engine = ChaosEngine(_config(failure_rate=1.0))
    with pytest.raises(ChaosFailureError):
        await engine.call("order-2", "accept", lambda: {"ok": True})


async def test_outage_window_blocks_calls():
    engine = ChaosEngine(_config())
    engine._outage_until = time.monotonic() + 10
    with pytest.raises(ChaosOutageError):
        await engine.call("order-3", "accept", lambda: {"ok": True})


async def test_concurrent_calls_for_the_same_key_only_run_the_effect_once():
    engine = ChaosEngine(_config())
    calls = []

    def make_result():
        calls.append(1)
        return {"n": len(calls)}

    results = await asyncio.gather(*(engine.call("order-4", "accept", make_result) for _ in range(20)))

    assert len(calls) == 1
    assert all(result == results[0] for result in results)


def test_toggle_outage_flips_and_reports_state():
    engine = ChaosEngine(_config())

    assert engine.is_in_outage() is False
    assert engine.toggle_outage() is True
    assert engine.is_in_outage() is True
    assert engine.toggle_outage() is False
    assert engine.is_in_outage() is False
