from __future__ import annotations

ALL_STATUSES = (
    "placed",
    "confirmed",
    "preparing",
    "ready",
    "out_for_delivery",
    "delivered",
    "cancelled",
    "failed",
)

TERMINAL_STATUSES = frozenset({"delivered", "cancelled", "failed"})

NEXT_STATUS = {
    "placed": "confirmed",
    "confirmed": "preparing",
    "preparing": "ready",
    "ready": "out_for_delivery",
    "out_for_delivery": "delivered",
}

CANCELLABLE_FROM = frozenset({"placed", "confirmed"})
