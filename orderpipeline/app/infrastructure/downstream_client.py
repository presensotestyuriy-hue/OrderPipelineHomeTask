from __future__ import annotations

import httpx


class DownstreamClient:
    """HTTP client for the downstream simulator; raises on any non-2xx or connection failure and lets the caller retry."""

    def __init__(self, base_url: str, timeout_s: float = 5.0):
        self._client = httpx.AsyncClient(timeout=timeout_s)
        self._base_url = base_url.rstrip("/")

    async def restaurant_accept(self, order_id: str) -> dict:
        resp = await self._client.post(f"{self._base_url}/restaurants/{order_id}/accept")
        resp.raise_for_status()
        return resp.json()

    async def restaurant_prepare(self, order_id: str) -> dict:
        resp = await self._client.post(f"{self._base_url}/restaurants/{order_id}/prepare")
        resp.raise_for_status()
        return resp.json()

    async def courier_dispatch(self, order_id: str) -> dict:
        resp = await self._client.post(f"{self._base_url}/couriers/{order_id}/dispatch")
        resp.raise_for_status()
        return resp.json()

    async def courier_deliver(self, order_id: str) -> dict:
        resp = await self._client.post(f"{self._base_url}/couriers/{order_id}/deliver")
        resp.raise_for_status()
        return resp.json()

    async def aclose(self) -> None:
        await self._client.aclose()
