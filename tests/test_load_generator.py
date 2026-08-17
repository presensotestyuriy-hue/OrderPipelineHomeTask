from __future__ import annotations

import time

from orderpipeline.app.infrastructure.catalog import random_order_payload
from orderpipeline.app.infrastructure.load_generator import LoadGeneratorState


def test_random_order_payload_is_well_formed():
    payload = random_order_payload()

    assert payload["customer_name"]
    assert 1 <= len(payload["items"]) <= 4
    for item in payload["items"]:
        assert item["name"]
        assert item["quantity"] >= 1
        assert item["unit_price"] > 0


def test_rush_sets_an_absolute_rate_until_it_expires():
    state = LoadGeneratorState(base_rate=0.0)  # works even with nothing steady running

    state.start_rush(rate=20.0, duration_s=60.0)
    assert state.effective_rate == 20.0

    state.rush_until = time.monotonic() - 1  # simulate the rush having expired
    assert state.effective_rate == 0.0


def test_stop_rush_immediately_reverts_to_the_base_rate():
    state = LoadGeneratorState(base_rate=2.0)
    state.start_rush(rate=20.0, duration_s=60.0)
    assert state.effective_rate == 20.0

    state.stop_rush()

    assert state.effective_rate == 2.0
    assert state.status()["rush_active"] is False


def test_default_state_starts_fully_paused():
    state = LoadGeneratorState()

    assert state.effective_rate == 0.0
    assert state.status()["rush_active"] is False
    assert state.processing_enabled is False


def test_rush_ending_leaves_processing_enabled_so_the_backlog_keeps_draining():
    state = LoadGeneratorState()

    state.start_rush(rate=20.0, duration_s=60.0)
    assert state.processing_enabled is True

    state.rush_until = time.monotonic() - 1  # simulate the rush having expired on its own
    assert state.effective_rate == 0.0  # generation stops...
    assert state.processing_enabled is True  # ...but processing doesn't


def test_pause_stops_both_generation_and_processing():
    state = LoadGeneratorState()
    state.start_rush(rate=20.0, duration_s=60.0)

    state.pause()

    assert state.effective_rate == 0.0
    assert state.processing_enabled is False
    assert state.status()["rush_active"] is False


def test_set_rate_above_zero_enables_processing():
    state = LoadGeneratorState()

    state.set_rate(2.0)

    assert state.processing_enabled is True
