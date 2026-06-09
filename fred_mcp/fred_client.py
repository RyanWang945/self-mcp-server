"""Async FRED API client with normalization and TTL caching."""

from __future__ import annotations

import asyncio
from typing import Any

from fred_mcp.cache import TTLCache
from fred_mcp.config import FredConfig
from fred_mcp.errors import (
    FredNotFoundError,
    FredRateLimitError,
    FredRequestError,
    FredResponseError,
)
from fred_mcp.models import compact_request, normalize_observation

SERIES_SEARCH_TTL_SECONDS = 7 * 24 * 60 * 60
SERIES_METADATA_TTL_SECONDS = 30 * 24 * 60 * 60
OBSERVATIONS_TTL_SECONDS = 6 * 60 * 60
LATEST_OBSERVATION_TTL_SECONDS = 60 * 60
VINTAGE_DATES_TTL_SECONDS = 7 * 24 * 60 * 60


class FredClient:
    def __init__(
        self,
        config: FredConfig,
        *,
        cache: TTLCache | None = None,
        http_client: Any | None = None,
        retry_attempts: int = 3,
        retry_sleep_seconds: float = 0.5,
    ) -> None:
        self.config = config
        self.cache = cache or TTLCache()
        self._external_http_client = http_client is not None
        self._client = http_client
        self.retry_attempts = retry_attempts
        self.retry_sleep_seconds = retry_sleep_seconds

    async def aclose(self) -> None:
        if self._client is not None and not self._external_http_client:
            await self._client.aclose()

    async def search_series(self, *, query: str, **params: Any) -> tuple[dict[str, Any], bool]:
        payload, cached = await self._get(
            "series/search",
            {"search_text": query, **params},
            ttl_seconds=SERIES_SEARCH_TTL_SECONDS,
        )
        seriess = payload.get("seriess")
        if not isinstance(seriess, list):
            raise FredResponseError("FRED search response did not contain a seriess list.", endpoint="series/search")
        return {"seriess": seriess}, cached

    async def get_series(self, *, series_id: str) -> tuple[dict[str, Any], bool]:
        payload, cached = await self._get(
            "series",
            {"series_id": series_id},
            ttl_seconds=SERIES_METADATA_TTL_SECONDS,
        )
        seriess = payload.get("seriess")
        if not isinstance(seriess, list) or not seriess:
            raise FredNotFoundError(f"FRED series '{series_id}' was not found.", endpoint="series")
        return {"series": seriess[0]}, cached

    async def get_observations(self, *, series_id: str, **params: Any) -> tuple[dict[str, Any], bool]:
        payload, cached = await self._get(
            "series/observations",
            {"series_id": series_id, **params},
            ttl_seconds=OBSERVATIONS_TTL_SECONDS,
        )
        observations = payload.get("observations")
        if not isinstance(observations, list):
            raise FredResponseError(
                "FRED observations response did not contain an observations list.",
                endpoint="series/observations",
            )
        normalized = [normalize_observation(item) for item in observations]
        return {
            "count": payload.get("count", len(normalized)),
            "limit": payload.get("limit"),
            "offset": payload.get("offset"),
            "observations": normalized,
        }, cached

    async def get_latest_observation(self, *, series_id: str, **params: Any) -> tuple[dict[str, Any], bool]:
        payload, cached = await self._get(
            "series/observations",
            {"series_id": series_id, **params},
            ttl_seconds=LATEST_OBSERVATION_TTL_SECONDS,
        )
        observations = payload.get("observations")
        if not isinstance(observations, list):
            raise FredResponseError(
                "FRED latest observation response did not contain an observations list.",
                endpoint="series/observations",
            )
        normalized = [normalize_observation(item) for item in observations]
        return {"observations": normalized}, cached

    async def get_vintage_dates(self, *, series_id: str) -> tuple[dict[str, Any], bool]:
        payload, cached = await self._get(
            "series/vintagedates",
            {"series_id": series_id},
            ttl_seconds=VINTAGE_DATES_TTL_SECONDS,
        )
        vintage_dates = payload.get("vintage_dates")
        if not isinstance(vintage_dates, list):
            raise FredResponseError(
                "FRED vintage dates response did not contain a vintage_dates list.",
                endpoint="series/vintagedates",
            )
        return {"vintage_dates": vintage_dates}, cached

    async def _get(
        self,
        endpoint: str,
        params: dict[str, Any],
        *,
        ttl_seconds: int,
    ) -> tuple[dict[str, Any], bool]:
        sanitized = compact_request(params)
        cache_key = (endpoint, tuple(sorted(sanitized.items())))
        hit, cached_value = self.cache.get(cache_key)
        if hit:
            return cached_value, True

        request_params = {
            **sanitized,
            "api_key": self.config.api_key,
            "file_type": "json",
        }

        response_payload = await self._request_json(endpoint, request_params)
        self.cache.set(cache_key, response_payload, ttl_seconds)
        return response_payload, False

    async def _request_json(self, endpoint: str, request_params: dict[str, Any]) -> dict[str, Any]:
        client = self._ensure_client()
        url = f"{self.config.base_url}/{endpoint}"
        attempts = max(1, self.retry_attempts)

        for attempt in range(1, attempts + 1):
            try:
                response = await client.get(url, params=request_params)
            except Exception as exc:
                if attempt < attempts:
                    await self._sleep_before_retry(attempt)
                    continue
                raise FredRequestError(
                    "FRED API request failed.",
                    endpoint=endpoint,
                    retryable=True,
                ) from exc

            if response.status_code == 429:
                if attempt < attempts:
                    await self._sleep_before_retry(attempt)
                    continue
                raise FredRateLimitError(endpoint=endpoint)

            if response.status_code >= 500:
                if attempt < attempts:
                    await self._sleep_before_retry(attempt)
                    continue
                raise FredRequestError(
                    f"FRED API returned HTTP {response.status_code}.",
                    endpoint=endpoint,
                    status_code=response.status_code,
                    retryable=True,
                )

            if response.status_code in (400, 404):
                message = self._extract_error_message(response)
                raise FredNotFoundError(message, endpoint=endpoint, status_code=response.status_code)

            if response.status_code >= 400:
                message = self._extract_error_message(response)
                raise FredRequestError(
                    message,
                    endpoint=endpoint,
                    status_code=response.status_code,
                    retryable=False,
                )

            try:
                payload = response.json()
            except ValueError as exc:
                raise FredResponseError("FRED API response was not valid JSON.", endpoint=endpoint) from exc

            if not isinstance(payload, dict):
                raise FredResponseError("FRED API response JSON was not an object.", endpoint=endpoint)
            return payload

        raise FredRequestError("FRED API request failed after retries.", endpoint=endpoint, retryable=True)

    def _ensure_client(self) -> Any:
        if self._client is None:
            try:
                import httpx
            except ImportError as exc:
                raise FredRequestError(
                    "httpx is required to call the FRED API. Install project dependencies first.",
                    retryable=False,
                ) from exc
            self._client = httpx.AsyncClient(timeout=self.config.timeout_seconds)
        return self._client

    async def _sleep_before_retry(self, attempt: int) -> None:
        if self.retry_sleep_seconds <= 0:
            return
        await asyncio.sleep(self.retry_sleep_seconds * (2 ** (attempt - 1)))

    @staticmethod
    def _extract_error_message(response: Any) -> str:
        try:
            payload = response.json()
        except ValueError:
            return f"FRED API returned HTTP {response.status_code}."
        if isinstance(payload, dict):
            message = payload.get("error_message") or payload.get("message")
            if isinstance(message, str) and message:
                return message
        return f"FRED API returned HTTP {response.status_code}."
