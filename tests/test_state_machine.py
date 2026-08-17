from __future__ import annotations

from orderpipeline.common.state_machine import ALL_STATUSES, CANCELLABLE_FROM, NEXT_STATUS, TERMINAL_STATUSES


def test_every_non_terminal_status_has_a_next_step():
    non_terminal = set(ALL_STATUSES) - TERMINAL_STATUSES
    assert set(NEXT_STATUS.keys()) == non_terminal


def test_happy_path_chain_reaches_delivered():
    status = "placed"
    seen = [status]
    while status in NEXT_STATUS:
        status = NEXT_STATUS[status]
        seen.append(status)
    assert seen == ["placed", "confirmed", "preparing", "ready", "out_for_delivery", "delivered"]


def test_cancellable_only_before_the_kitchen_commits():
    assert CANCELLABLE_FROM == {"placed", "confirmed"}
    assert CANCELLABLE_FROM.isdisjoint(TERMINAL_STATUSES)
