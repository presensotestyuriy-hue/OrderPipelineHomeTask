from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Every env var the app service reads, typed in one place instead of scattered os.environ.get() calls."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    downstream_simulator_url: str = "http://downstream-simulator:8002"
    worker_concurrency: int = 20
    default_rate: float = 0.0


@lru_cache
def get_settings() -> Settings:
    """Builds Settings once per process and reuses it - one canonical instance, not N separate env reads."""
    return Settings()
