"""MCP tool implementations for FRED."""

from __future__ import annotations

from typing import Any

from fred_mcp.config import get_config
from fred_mcp.errors import (
    FredError,
    FredLimitTooLargeError,
    FredNoValidObservationError,
    FredResponseError,
)
from fred_mcp.fred_client import FredClient
from fred_mcp.models import (
    DEFAULT_OBSERVATION_LIMIT,
    MAX_OBSERVATION_LIMIT,
    FredAggregationMethod,
    FredFrequency,
    FredSearchFilterVariable,
    FredSearchOrderBy,
    FredUnits,
    SortOrder,
    compact_request,
    enum_value,
    error_envelope,
    ok_envelope,
)

CANONICAL_SERIES: dict[str, dict[str, str]] = {
    "policy_rate": {
        "series_id": "FEDFUNDS",
        "title": "Federal Funds Effective Rate",
        "default_units": "lin",
        "description": "Default policy-rate proxy for broad U.S. macro snapshots.",
    },
    "unemployment_rate": {
        "series_id": "UNRATE",
        "title": "Unemployment Rate",
        "default_units": "lin",
        "description": "Default headline U.S. unemployment-rate series.",
    },
    "cpi": {
        "series_id": "CPIAUCSL",
        "title": "Consumer Price Index for All Urban Consumers: All Items in U.S. City Average",
        "default_units": "lin",
        "description": "Default CPI index-level series; this is not itself an inflation rate.",
    },
    "real_gdp": {
        "series_id": "GDPC1",
        "title": "Real Gross Domestic Product",
        "default_units": "lin",
        "description": "Default real U.S. GDP level series.",
    },
    "gdp": {
        "series_id": "GDP",
        "title": "Gross Domestic Product",
        "default_units": "lin",
        "description": "Default nominal U.S. GDP level series.",
    },
    "ten_year_treasury_yield": {
        "series_id": "DGS10",
        "title": "Market Yield on U.S. Treasury Securities at 10-Year Constant Maturity",
        "default_units": "lin",
        "description": "Default 10-year Treasury yield series.",
    },
    "m2": {
        "series_id": "M2SL",
        "title": "M2",
        "default_units": "lin",
        "description": "Default U.S. M2 money stock series.",
    },
}

DEFAULT_MACRO_SNAPSHOT_INDICATORS = [
    "policy_rate",
    "unemployment_rate",
    "cpi",
    "real_gdp",
    "ten_year_treasury_yield",
]

_default_client: FredClient | None = None


def set_default_client(client: FredClient | None) -> None:
    global _default_client
    _default_client = client


def get_default_client() -> FredClient:
    global _default_client
    if _default_client is None:
        _default_client = FredClient(get_config())
    return _default_client


async def fred_search_series(
    query: str,
    limit: int = 10,
    order_by: FredSearchOrderBy | None = None,
    sort_order: SortOrder = SortOrder.asc,
    filter_variable: FredSearchFilterVariable | None = None,
    filter_value: str | None = None,
    tag_names: str | None = None,
) -> dict[str, Any]:
    """Search FRED series by keyword."""
    endpoint = "series/search"
    request = compact_request(
        {
            "query": query,
            "limit": limit,
            "order_by": order_by,
            "sort_order": sort_order,
            "filter_variable": filter_variable,
            "filter_value": filter_value,
            "tag_names": tag_names,
        }
    )
    try:
        payload, cached = await get_default_client().search_series(
            query=query,
            limit=limit,
            order_by=order_by,
            sort_order=sort_order,
            filter_variable=filter_variable,
            filter_value=filter_value,
            tag_names=tag_names,
        )
        return ok_envelope(endpoint=endpoint, data=payload["seriess"], request=request, cached=cached)
    except FredError as exc:
        return error_envelope(endpoint=endpoint, error=exc, request=request)


async def fred_get_series(series_id: str) -> dict[str, Any]:
    """Get FRED metadata for one series."""
    endpoint = "series"
    request = compact_request({"series_id": series_id})
    try:
        payload, cached = await get_default_client().get_series(series_id=series_id)
        return ok_envelope(endpoint=endpoint, data=payload["series"], request=request, cached=cached)
    except FredError as exc:
        return error_envelope(endpoint=endpoint, error=exc, request=request)


async def fred_get_observations(
    series_id: str,
    observation_start: str | None = None,
    observation_end: str | None = None,
    realtime_start: str | None = None,
    realtime_end: str | None = None,
    units: FredUnits = FredUnits.lin,
    frequency: FredFrequency | None = None,
    aggregation_method: FredAggregationMethod | None = None,
    sort_order: SortOrder = SortOrder.asc,
    limit: int = DEFAULT_OBSERVATION_LIMIT,
    offset: int = 0,
) -> dict[str, Any]:
    """Get FRED observations for one series."""
    endpoint = "series/observations"
    request = compact_request(
        {
            "series_id": series_id,
            "observation_start": observation_start,
            "observation_end": observation_end,
            "realtime_start": realtime_start,
            "realtime_end": realtime_end,
            "units": units,
            "frequency": frequency,
            "aggregation_method": aggregation_method,
            "sort_order": sort_order,
            "limit": limit,
            "offset": offset,
        }
    )
    try:
        _validate_limit(limit)
        payload, cached = await get_default_client().get_observations(
            series_id=series_id,
            observation_start=observation_start,
            observation_end=observation_end,
            realtime_start=realtime_start,
            realtime_end=realtime_end,
            units=units,
            frequency=frequency,
            aggregation_method=aggregation_method,
            sort_order=sort_order,
            limit=limit,
            offset=offset,
        )
        data = {
            "count": payload["count"],
            "limit": payload["limit"],
            "offset": payload["offset"],
            "observations": payload["observations"],
        }
        warnings = []
        if isinstance(payload["count"], int) and payload["count"] > limit:
            warnings.append("Result set was truncated by limit; use offset to page through more observations.")
        return ok_envelope(endpoint=endpoint, data=data, request=request, cached=cached, warnings=warnings)
    except FredError as exc:
        return error_envelope(endpoint=endpoint, error=exc, request=request)


async def fred_get_latest_observation(
    series_id: str,
    units: FredUnits = FredUnits.lin,
) -> dict[str, Any]:
    """Get the latest non-null FRED observation for one series."""
    endpoint = "series/observations"
    base_request = {"series_id": series_id, "units": units, "sort_order": SortOrder.desc}
    try:
        data, cached, used_limit = await _find_latest_non_null(series_id=series_id, units=units)
        request = compact_request({**base_request, "limit": used_limit})
        return ok_envelope(endpoint=endpoint, data=data, request=request, cached=cached)
    except FredError as exc:
        request = compact_request({**base_request, "limit": 50})
        return error_envelope(endpoint=endpoint, error=exc, request=request)


async def fred_get_vintage_dates(series_id: str) -> dict[str, Any]:
    """Get FRED vintage dates for one series."""
    endpoint = "series/vintagedates"
    request = compact_request({"series_id": series_id})
    try:
        payload, cached = await get_default_client().get_vintage_dates(series_id=series_id)
        return ok_envelope(endpoint=endpoint, data=payload["vintage_dates"], request=request, cached=cached)
    except FredError as exc:
        return error_envelope(endpoint=endpoint, error=exc, request=request)


async def fred_get_canonical_indicators(include_metadata: bool = True) -> dict[str, Any]:
    """List built-in canonical macro indicator mappings."""
    endpoint = "canonical/catalog"
    request = compact_request({"include_metadata": include_metadata})
    data = []
    warnings: list[str] = []
    cached = False

    for key, item in CANONICAL_SERIES.items():
        output = {"key": key, **item}
        if include_metadata:
            try:
                series_payload, item_cached = await get_default_client().get_series(series_id=item["series_id"])
                cached = cached and item_cached if data else item_cached
                output.update(_pick_series_metadata(series_payload["series"], include_notes=False))
            except FredError as exc:
                output["metadata_error"] = {
                    "code": exc.code,
                    "message": exc.message,
                    "retryable": exc.retryable,
                }
                warnings.append(f"Metadata lookup failed for {key}.")
        data.append(output)

    return ok_envelope(endpoint=endpoint, data=data, request=request, cached=cached, warnings=warnings)


async def fred_get_macro_snapshot(
    indicators: list[str] | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    units: FredUnits = FredUnits.lin,
    include_metadata: bool = True,
    latest_only: bool = True,
) -> dict[str, Any]:
    """Get latest values or a bounded range for canonical macro indicators."""
    endpoint = "canonical/macro_snapshot"
    selected = indicators or DEFAULT_MACRO_SNAPSHOT_INDICATORS
    request = compact_request(
        {
            "indicators": selected,
            "start_date": start_date,
            "end_date": end_date,
            "units": units,
            "include_metadata": include_metadata,
            "latest_only": latest_only,
        }
    )

    unknown = [key for key in selected if key not in CANONICAL_SERIES]
    if unknown:
        error = FredResponseError(f"Unknown canonical indicators: {', '.join(unknown)}.", endpoint=endpoint)
        return error_envelope(endpoint=endpoint, error=error, request=request)

    if not latest_only and start_date is None:
        error = FredResponseError(
            "start_date is required when latest_only=false to avoid oversized tool responses.",
            endpoint=endpoint,
        )
        return error_envelope(endpoint=endpoint, error=error, request=request)

    data = []
    warnings: list[str] = []
    cached_flags: list[bool] = []
    for key in selected:
        item, item_warnings, item_cached = await _macro_snapshot_item(
            key=key,
            units=units,
            include_metadata=include_metadata,
            latest_only=latest_only,
            start_date=start_date,
            end_date=end_date,
        )
        data.append(item)
        warnings.extend(item_warnings)
        cached_flags.append(item_cached)

    if "cpi" in selected:
        warnings.append("cpi returns an index level, not an inflation rate.")

    return ok_envelope(
        endpoint=endpoint,
        data=data,
        request=request,
        cached=bool(cached_flags) and all(cached_flags),
        warnings=warnings,
    )


async def _macro_snapshot_item(
    *,
    key: str,
    units: FredUnits,
    include_metadata: bool,
    latest_only: bool,
    start_date: str | None,
    end_date: str | None,
) -> tuple[dict[str, Any], list[str], bool]:
    catalog_item = CANONICAL_SERIES[key]
    series_id = catalog_item["series_id"]
    output: dict[str, Any] = {
        "key": key,
        "series_id": series_id,
        "title": catalog_item["title"],
    }
    warnings: list[str] = []
    cached_flags: list[bool] = []

    try:
        if include_metadata:
            series_payload, metadata_cached = await get_default_client().get_series(series_id=series_id)
            output.update(_pick_series_metadata(series_payload["series"], include_notes=False))
            cached_flags.append(metadata_cached)

        if latest_only:
            latest, latest_cached, _used_limit = await _find_latest_non_null(series_id=series_id, units=units)
            output["latest"] = latest
            cached_flags.append(latest_cached)
        else:
            observations_payload, observations_cached = await get_default_client().get_observations(
                series_id=series_id,
                observation_start=start_date,
                observation_end=end_date,
                units=units,
                sort_order=SortOrder.asc,
                limit=DEFAULT_OBSERVATION_LIMIT,
                offset=0,
            )
            output["observations"] = observations_payload["observations"]
            cached_flags.append(observations_cached)
    except FredError as exc:
        output["error"] = {
            "code": exc.code,
            "message": exc.message,
            "retryable": exc.retryable,
        }
        warnings.append(f"{key} failed: {exc.message}")

    return output, warnings, bool(cached_flags) and all(cached_flags)


async def _find_latest_non_null(
    *,
    series_id: str,
    units: FredUnits,
) -> tuple[dict[str, Any], bool, int]:
    cached_flags: list[bool] = []
    for limit in (10, 50):
        payload, cached = await get_default_client().get_latest_observation(
            series_id=series_id,
            units=units,
            sort_order=SortOrder.desc,
            limit=limit,
            offset=0,
        )
        cached_flags.append(cached)
        for observation in payload["observations"]:
            if observation.get("value") is not None:
                return observation, bool(cached_flags) and all(cached_flags), limit
    raise FredNoValidObservationError(series_id)


def _validate_limit(limit: int) -> None:
    if limit > MAX_OBSERVATION_LIMIT:
        raise FredLimitTooLargeError(limit=limit, max_limit=MAX_OBSERVATION_LIMIT)
    if limit < 1:
        raise FredResponseError("limit must be positive.", endpoint="series/observations")


def _pick_series_metadata(series: dict[str, Any], *, include_notes: bool) -> dict[str, Any]:
    keys = [
        "id",
        "title",
        "frequency",
        "units",
        "seasonal_adjustment",
        "observation_start",
        "observation_end",
        "last_updated",
    ]
    if include_notes:
        keys.append("notes")
    return {key: series[key] for key in keys if key in series}


ALL_TOOLS = [
    fred_search_series,
    fred_get_series,
    fred_get_observations,
    fred_get_latest_observation,
    fred_get_vintage_dates,
    fred_get_canonical_indicators,
    fred_get_macro_snapshot,
]
