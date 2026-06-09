import asyncio

from fred_mcp.config import FredConfig
from fred_mcp.fred_client import FredClient


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class FakeHTTPClient:
    def __init__(self):
        self.calls = []

    async def get(self, url, params):
        self.calls.append({"url": url, "params": params})
        return FakeResponse(
            200,
            {
                "count": 2,
                "limit": params["limit"],
                "offset": params["offset"],
                "observations": [
                    {
                        "date": "2026-01-01",
                        "value": ".",
                        "realtime_start": "2026-05-13",
                        "realtime_end": "2026-05-13",
                    },
                    {
                        "date": "2026-02-01",
                        "value": "4.5",
                        "realtime_start": "2026-05-13",
                        "realtime_end": "2026-05-13",
                    },
                ],
            },
        )


def run(coro):
    return asyncio.run(coro)


def test_client_injects_api_key_but_cache_key_uses_sanitized_params():
    http_client = FakeHTTPClient()
    client = FredClient(
        FredConfig(api_key="secret", base_url="https://example.test/fred"),
        http_client=http_client,
        retry_sleep_seconds=0,
    )

    first, first_cached = run(
        client.get_observations(series_id="FEDFUNDS", units="lin", sort_order="asc", limit=1000, offset=0)
    )
    second, second_cached = run(
        client.get_observations(series_id="FEDFUNDS", units="lin", sort_order="asc", limit=1000, offset=0)
    )

    assert first_cached is False
    assert second_cached is True
    assert len(http_client.calls) == 1
    assert http_client.calls[0]["params"]["api_key"] == "secret"
    assert http_client.calls[0]["params"]["file_type"] == "json"
    assert first == second
    assert first["observations"][0]["value"] is None
    assert first["observations"][1]["value"] == 4.5
