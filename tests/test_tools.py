import asyncio

from fred_mcp.models import FredUnits
from fred_mcp.tools import (
    fred_get_canonical_indicators,
    fred_get_latest_observation,
    fred_get_macro_snapshot,
    fred_get_observations,
    set_default_client,
)


class FakeClient:
    def __init__(self):
        self.latest_limits = []
        self.observation_requests = []

    async def get_series(self, *, series_id):
        return {
            "series": {
                "id": series_id,
                "title": f"Title {series_id}",
                "frequency": "Monthly",
                "units": "Percent",
                "seasonal_adjustment": "Seasonally Adjusted",
                "notes": "long notes should not be included in macro snapshot metadata",
            }
        }, False

    async def get_observations(self, *, series_id, **params):
        self.observation_requests.append({"series_id": series_id, **params})
        return {
            "count": 1,
            "limit": params.get("limit"),
            "offset": params.get("offset"),
            "observations": [
                {
                    "date": "2026-04-01",
                    "value": 4.25,
                    "realtime_start": "2026-05-13",
                    "realtime_end": "2026-05-13",
                }
            ],
        }, False

    async def get_latest_observation(self, *, series_id, **params):
        self.latest_limits.append(params["limit"])
        if params["limit"] == 10:
            return {
                "observations": [
                    {"date": "2026-05-01", "value": None},
                    {"date": "2026-04-01", "value": None},
                ]
            }, False
        return {
            "observations": [
                {"date": "2026-03-01", "value": None},
                {
                    "date": "2026-02-01",
                    "value": 4.25,
                    "realtime_start": "2026-05-13",
                    "realtime_end": "2026-05-13",
                },
            ]
        }, False


def run(coro):
    return asyncio.run(coro)


def setup_function():
    set_default_client(None)


def test_observations_limit_too_large_returns_error_envelope():
    result = run(fred_get_observations(series_id="FEDFUNDS", limit=5001))

    assert result["ok"] is False
    assert result["error"]["code"] == "FRED_LIMIT_TOO_LARGE"
    assert result["error"]["retryable"] is False


def test_observations_default_limit_is_1000():
    fake = FakeClient()
    set_default_client(fake)

    result = run(fred_get_observations(series_id="FEDFUNDS"))

    assert result["ok"] is True
    assert fake.observation_requests[0]["limit"] == 1000
    assert result["request"]["limit"] == 1000
    assert "endpoint" not in result["request"]


def test_latest_observation_uses_10_then_50_strategy():
    fake = FakeClient()
    set_default_client(fake)

    result = run(fred_get_latest_observation(series_id="FEDFUNDS", units=FredUnits.lin))

    assert result["ok"] is True
    assert fake.latest_limits == [10, 50]
    assert result["data"]["value"] == 4.25
    assert result["request"]["limit"] == 50


def test_canonical_indicators_can_return_local_catalog_without_metadata():
    result = run(fred_get_canonical_indicators(include_metadata=False))

    assert result["ok"] is True
    keys = {item["key"] for item in result["data"]}
    assert {"policy_rate", "unemployment_rate", "cpi"}.issubset(keys)


def test_macro_snapshot_rejects_range_without_start_date():
    result = run(fred_get_macro_snapshot(latest_only=False))

    assert result["ok"] is False
    assert "start_date is required" in result["error"]["message"]


def test_macro_snapshot_uses_compact_metadata():
    fake = FakeClient()
    set_default_client(fake)

    result = run(fred_get_macro_snapshot(indicators=["unemployment_rate"], include_metadata=True))

    assert result["ok"] is True
    assert result["data"][0]["frequency"] == "Monthly"
    assert "notes" not in result["data"][0]
    assert "endpoint" not in result["request"]
