"""Shared types, enums, constants, and response helpers."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Any

from fred_mcp.errors import FredError

MAX_OBSERVATION_LIMIT = 5000
DEFAULT_OBSERVATION_LIMIT = 1000


class FredUnits(str, Enum):
    lin = "lin"
    chg = "chg"
    ch1 = "ch1"
    pch = "pch"
    pc1 = "pc1"
    pca = "pca"
    cch = "cch"
    cca = "cca"
    log = "log"


class FredAggregationMethod(str, Enum):
    avg = "avg"
    sum = "sum"
    eop = "eop"


class FredFrequency(str, Enum):
    d = "d"
    w = "w"
    bw = "bw"
    m = "m"
    q = "q"
    sa = "sa"
    a = "a"
    wef = "wef"
    weth = "weth"
    wew = "wew"
    wetu = "wetu"
    wem = "wem"
    wesu = "wesu"
    wesa = "wesa"
    bwew = "bwew"
    bwem = "bwem"


class SortOrder(str, Enum):
    asc = "asc"
    desc = "desc"


class FredSearchOrderBy(str, Enum):
    search_rank = "search_rank"
    series_id = "series_id"
    title = "title"
    units = "units"
    frequency = "frequency"
    seasonal_adjustment = "seasonal_adjustment"
    realtime_start = "realtime_start"
    realtime_end = "realtime_end"
    last_updated = "last_updated"
    observation_start = "observation_start"
    observation_end = "observation_end"
    popularity = "popularity"
    group_popularity = "group_popularity"


class FredSearchFilterVariable(str, Enum):
    frequency = "frequency"
    units = "units"
    seasonal_adjustment = "seasonal_adjustment"


Envelope = dict[str, Any]


def utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def enum_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    return value


def compact_request(params: dict[str, Any]) -> dict[str, Any]:
    return {key: enum_value(value) for key, value in params.items() if value is not None}


def ok_envelope(
    *,
    endpoint: str,
    data: Any,
    request: dict[str, Any],
    cached: bool = False,
    warnings: list[str] | None = None,
) -> Envelope:
    return {
        "ok": True,
        "data": data,
        "meta": {
            "source": "FRED",
            "endpoint": endpoint,
            "cached": cached,
            "fetched_at": utc_now_iso(),
        },
        "request": compact_request(request),
        "warnings": warnings or [],
    }


def error_envelope(
    *,
    endpoint: str,
    error: FredError,
    request: dict[str, Any] | None = None,
    cached: bool = False,
    warnings: list[str] | None = None,
) -> Envelope:
    return {
        "ok": False,
        "error": {
            "code": error.code,
            "message": error.message,
            "retryable": error.retryable,
        },
        "meta": {
            "source": "FRED",
            "endpoint": error.endpoint or endpoint,
            "cached": cached,
            "fetched_at": utc_now_iso(),
        },
        "request": compact_request(request or {}),
        "warnings": warnings or [],
    }


def normalize_observation(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "date": raw.get("date"),
        "value": normalize_value(raw.get("value")),
        "realtime_start": raw.get("realtime_start"),
        "realtime_end": raw.get("realtime_end"),
    }


def normalize_value(value: Any) -> float | None:
    if value in (None, "."):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
