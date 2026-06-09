from fred_mcp.errors import FredRateLimitError
from fred_mcp.models import error_envelope, normalize_observation, ok_envelope


def test_normalize_observation_converts_missing_and_float_values():
    assert normalize_observation({"date": "2026-01-01", "value": "."})["value"] is None
    assert normalize_observation({"date": "2026-01-01", "value": "4.25"})["value"] == 4.25


def test_ok_envelope_shape():
    result = ok_envelope(
        endpoint="series",
        data={"id": "FEDFUNDS"},
        request={"series_id": "FEDFUNDS"},
        cached=False,
    )

    assert result["ok"] is True
    assert result["data"] == {"id": "FEDFUNDS"}
    assert result["meta"]["source"] == "FRED"
    assert result["meta"]["endpoint"] == "series"
    assert result["request"] == {"series_id": "FEDFUNDS"}
    assert result["warnings"] == []


def test_error_envelope_shape():
    result = error_envelope(
        endpoint="series/observations",
        error=FredRateLimitError(endpoint="series/observations"),
        request={"series_id": "FEDFUNDS"},
    )

    assert result["ok"] is False
    assert result["error"]["code"] == "FRED_RATE_LIMIT"
    assert result["error"]["retryable"] is True
    assert result["meta"]["source"] == "FRED"
