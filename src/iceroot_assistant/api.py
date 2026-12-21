from __future__ import annotations

import asyncio
from typing import Any

import httpx


class IceRootAPIError(RuntimeError):
    pass


class IceRootAPI:
    """Read-only client for the official public IceRoot API."""

    def __init__(self, base_url: str, network: str = "testnet") -> None:
        self.network = network
        self.client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(15.0),
            headers={"User-Agent": "iceroot-node-assistant/0.1"},
        )

    @property
    def network_identifier(self) -> dict[str, dict[str, str]]:
        return {
            "network_identifier": {"blockchain": "iceroot", "network": self.network}
        }

    async def close(self) -> None:
        await self.client.aclose()

    async def _post(
        self, path: str, payload: dict[str, Any], attempts: int = 3
    ) -> dict[str, Any]:
        last: Exception | None = None
        for attempt in range(attempts):
            try:
                response = await self.client.post(path, json=payload)
                response.raise_for_status()
                body = response.json()
                if isinstance(body, dict) and body.get("message") and body.get("code"):
                    raise IceRootAPIError(str(body.get("message")))
                if not isinstance(body, dict):
                    raise IceRootAPIError("unexpected_response")
                return body
            except (httpx.HTTPError, ValueError, IceRootAPIError) as exc:
                last = exc
                if attempt + 1 < attempts:
                    await asyncio.sleep(2**attempt)
        raise IceRootAPIError(
            type(last).__name__ if last else "request_failed"
        ) from last

    async def network_status(self) -> dict[str, Any]:
        return await self._post("/api/network/status", self.network_identifier)

    async def validator(self, identifier: str) -> dict[str, Any]:
        field = (
            "address" if identifier.lower().startswith(("tice1", "ice1")) else "name"
        )
        payload = {
            **self.network_identifier,
            "validator_identifier": {field: identifier},
        }
        return await self._post("/api/validator", payload)

    async def validator_list(self, limit: int = 100, offset: int = 0) -> dict[str, Any]:
        payload: dict[str, Any] = {**self.network_identifier, "limit": min(limit, 100)}
        if offset:
            payload["offset"] = offset
        return await self._post("/api/validator/list", payload)

    async def round_validators(self) -> dict[str, Any]:
        return await self._post("/api/round/validators", self.network_identifier)

    async def finality_stall(self) -> dict[str, Any]:
        return await self._post("/api/finality/stall", self.network_identifier)

    async def missed_slots(self, limit: int = 100) -> dict[str, Any]:
        return await self._post(
            "/indexer/api/search/missed-slots",
            {**self.network_identifier, "limit": min(limit, 100)},
        )

    async def latest_release(self) -> dict[str, Any]:
        url = "https://api.github.com/repos/iceroot-network/heartwood-core/releases/latest"
        try:
            response = await self.client.get(url)
            response.raise_for_status()
            body = response.json()
            return body if isinstance(body, dict) else {}
        except (httpx.HTTPError, ValueError) as exc:
            raise IceRootAPIError("release_check_failed") from exc
