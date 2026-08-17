from __future__ import annotations

import psutil

_process = psutil.Process()
_process.cpu_percent(interval=None)  # first call always reports 0 - prime it at import time


def process_usage() -> dict:
    return {
        "cpu_percent": round(_process.cpu_percent(interval=None), 1),
        "memory_mb": round(_process.memory_info().rss / (1024 * 1024), 1),
    }
