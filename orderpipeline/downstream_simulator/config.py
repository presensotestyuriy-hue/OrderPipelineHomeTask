from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Per-request flakiness only - full outages are manual-only (see chaos.py), not an env setting."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    restaurant_failure_rate: float = 0.08
    restaurant_min_latency_ms: int = 80
    restaurant_max_latency_ms: int = 600

    courier_failure_rate: float = 0.08
    courier_min_latency_ms: int = 100
    courier_max_latency_ms: int = 900


@lru_cache
def get_settings() -> Settings:
    return Settings()
