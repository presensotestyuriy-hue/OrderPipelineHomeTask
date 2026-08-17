from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field

from orderpipeline.app.infrastructure.broadcaster import Broadcaster
from orderpipeline.app.infrastructure.downstream_client import DownstreamClient
from orderpipeline.common.state_machine import ALL_STATUSES


@dataclass
class PipelineState:
    """In-memory work queue + live counters for one running app process - Postgres stays the source of truth."""

    downstream: DownstreamClient
    broadcaster: Broadcaster
    queue: "asyncio.Queue[tuple[uuid.UUID, str]]" = field(default_factory=asyncio.Queue)
    status_counts: dict[str, int] = field(default_factory=lambda: {status: 0 for status in ALL_STATUSES})
    totals: dict[str, int] = field(default_factory=dict)

    def record_new(self, status: str) -> None:
        self.status_counts[status] = self.status_counts.get(status, 0) + 1
        self.totals["ingested_total"] = self.totals.get("ingested_total", 0) + 1
        self.totals[f"{status}_total"] = self.totals.get(f"{status}_total", 0) + 1

    def record_transition(self, from_status: str, to_status: str) -> None:
        self.status_counts[from_status] = self.status_counts.get(from_status, 0) - 1
        self.status_counts[to_status] = self.status_counts.get(to_status, 0) + 1
        self.totals[f"{to_status}_total"] = self.totals.get(f"{to_status}_total", 0) + 1
