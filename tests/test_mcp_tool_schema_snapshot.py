import inspect
from typing import get_type_hints

from fred_mcp.models import FredAggregationMethod, FredFrequency, FredUnits, SortOrder
from akshare_mcp.tools import ALL_TOOLS as AKSHARE_TOOLS
from fred_mcp.tools import ALL_TOOLS, fred_get_observations


def test_tool_names_snapshot():
    assert [tool.__name__ for tool in ALL_TOOLS] == [
        "fred_search_series",
        "fred_get_series",
        "fred_get_observations",
        "fred_get_latest_observation",
        "fred_get_vintage_dates",
        "fred_get_canonical_indicators",
        "fred_get_macro_snapshot",
    ]


def test_akshare_tool_names_snapshot():
    assert [tool.__name__ for tool in AKSHARE_TOOLS] == [
        "akshare_stock_zh_a_code_name",
        "akshare_stock_profile_cninfo",
        "akshare_stock_valuation_em",
        "akshare_stock_financial_abstract",
        "akshare_stock_basic_metrics",
    ]


def test_observations_schema_snapshot():
    signature = inspect.signature(fred_get_observations)
    type_hints = get_type_hints(fred_get_observations)

    assert list(signature.parameters) == [
        "series_id",
        "observation_start",
        "observation_end",
        "realtime_start",
        "realtime_end",
        "units",
        "frequency",
        "aggregation_method",
        "sort_order",
        "limit",
        "offset",
    ]
    assert signature.parameters["series_id"].default is inspect.Signature.empty
    assert type_hints["series_id"] is str
    assert signature.parameters["units"].default == FredUnits.lin
    assert type_hints["units"] is FredUnits
    assert type_hints["frequency"] == FredFrequency | None
    assert type_hints["aggregation_method"] == FredAggregationMethod | None
    assert signature.parameters["sort_order"].default == SortOrder.asc
    assert signature.parameters["limit"].default == 1000
    assert signature.parameters["offset"].default == 0


def test_enum_values_snapshot():
    assert [item.value for item in FredUnits] == [
        "lin",
        "chg",
        "ch1",
        "pch",
        "pc1",
        "pca",
        "cch",
        "cca",
        "log",
    ]
    assert [item.value for item in FredAggregationMethod] == ["avg", "sum", "eop"]
    assert [item.value for item in SortOrder] == ["asc", "desc"]
