# FRED FastMCP Server 设计文档

## 1. 背景

本项目计划实现一个基于 FastMCP 的 MCP Server，用于接入 FRED API，向 MCP 客户端提供金融和宏观经济数据查询能力。

FRED 是 Federal Reserve Bank of St. Louis 提供的经济数据服务，覆盖利率、通胀、就业、GDP、货币供应、金融市场等大量时间序列。MCP Server 的职责是把 FRED 的 HTTP API 封装成结构化、可被 LLM 安全调用的工具。

参考文档：

- FastMCP: https://gofastmcp.com/
- FRED API: https://fred.stlouisfed.org/docs/api/fred/
- FRED series observations: https://fred.stlouisfed.org/docs/api/fred/series_observations.html

## 2. 设计目标

第一版目标：

- 提供只读金融和宏观数据查询能力。
- 使用 FastMCP 暴露 MCP tools。
- 支持通过关键词搜索 FRED series。
- 支持查询 series 元数据。
- 支持查询历史观测值和最新观测值。
- 支持 FRED 原生的单位转换、频率聚合和实时版本参数。
- 返回稳定、结构化、便于 LLM 消费的 JSON。
- API key 只从环境变量读取，不暴露给 MCP tool 参数。
- P1 支持内置 canonical macro indicators，稳定处理常见宏观查询。

非目标：

- 第一版不做写入型能力。
- 第一版不做复杂统计分析或投资建议。
- 第一版不做认证代理或多用户密钥管理。
- 第一版不引入 Redis、数据库等外部持久化依赖。

## 3. 总体架构

```text
MCP Client
   |
   | MCP tool call
   v
FastMCP Server
   |
   | typed Python function
   v
Tool Layer
   |
   | validated request
   v
FRED Client
   |
   | HTTPS
   v
FRED API
```

推荐目录结构：

```text
self-mcp-server/
  main.py
  fred_mcp/
    __init__.py
    server.py
    config.py
    fred_client.py
    models.py
    tools.py
    errors.py
  tests/
    test_fred_client.py
    test_tools.py
  docs/
    fred_fastmcp_design.md
  README.md
  pyproject.toml
```

模块职责：

- `main.py`: 进程入口，启动 FastMCP server。
- `fred_mcp/server.py`: 创建 FastMCP 实例，注册 tools/resources/prompts。
- `fred_mcp/config.py`: 读取环境变量和默认配置。
- `fred_mcp/fred_client.py`: 封装 FRED HTTP 请求、重试、错误处理、响应规范化。
- `fred_mcp/models.py`: 定义 Pydantic 模型和枚举。
- `fred_mcp/tools.py`: 定义 MCP tools。
- `fred_mcp/errors.py`: 定义统一异常类型和错误映射。

## 4. 统一返回 Envelope

所有 MCP tools 都应返回统一 envelope，避免 Jarvis 的 ToolRuntime / ReActLoop 为每个 tool 单独写解析逻辑。

成功返回：

```json
{
  "ok": true,
  "data": {},
  "meta": {
    "source": "FRED",
    "endpoint": "series/observations",
    "cached": false,
    "fetched_at": "2026-05-13T12:00:00Z"
  },
  "request": {
    "series_id": "FEDFUNDS",
    "observation_start": "2020-01-01",
    "units": "lin"
  },
  "warnings": []
}
```

错误返回：

```json
{
  "ok": false,
  "error": {
    "code": "FRED_RATE_LIMIT",
    "message": "FRED API rate limit reached",
    "retryable": true
  },
  "meta": {
    "source": "FRED",
    "endpoint": "series/observations",
    "cached": false,
    "fetched_at": "2026-05-13T12:00:00Z"
  },
  "request": {
    "series_id": "FEDFUNDS"
  },
  "warnings": []
}
```

字段规则：

- `ok`: 调用是否成功。
- `data`: 成功时的业务数据。
- `error`: 失败时的结构化错误。
- `meta.source`: 固定为 `FRED`。
- `meta.endpoint`: 逻辑 endpoint，例如 `series/observations`。
- `meta.cached`: 结果是否来自缓存。
- `meta.fetched_at`: 服务端获取或生成响应的 UTC 时间。
- `request`: 脱敏后的实际请求参数，不包含 `api_key`。
- `warnings`: 非致命提醒，例如数据频率不一致、结果被 limit 截断、CPI 是价格指数而非通胀率。

Jarvis 处理建议：

- `ok=false` 且 `error.retryable=true`: 可以稍后重试或使用缓存。
- `ok=false` 且 `error.retryable=false`: 让模型修正参数或向用户解释。
- `warnings` 非空：最终回答中应向用户提醒。

## 5. 配置设计

环境变量：

```text
FRED_API_KEY=your_fred_api_key
FRED_TIMEOUT_SECONDS=10
FRED_CACHE_TTL_SECONDS=3600
```

配置规则：

- `FRED_API_KEY` 必填。
- `FRED_TIMEOUT_SECONDS` 默认 `10`。
- `FRED_CACHE_TTL_SECONDS` 默认 `3600`，作为未显式配置分类 TTL 时的 fallback。
- 所有请求默认追加 `file_type=json`。
- API key 不允许作为 tool 参数传入。

## 6. 依赖设计

建议依赖：

```toml
dependencies = [
  "fastmcp",
  "httpx",
  "pydantic",
  "python-dotenv",
]
```

可选后续依赖：

```toml
dependencies = [
  "cachetools",
]
```

第一版可以先使用简单内存缓存，不强制引入 `cachetools`。

## 7. 参数模型和枚举

固定取值参数必须用枚举，不使用裸 `str | None`。这样 FastMCP / Pydantic 能生成准确 schema，LLM 也更不容易传出非法参数。

建议模型：

```python
from enum import Enum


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
```

后续可继续补充：

- `FredOutputType`
- release/category 相关枚举

## 8. MCP Tools 设计

### 8.1 `fred_search_series`

用途：按关键词搜索 FRED series，解决用户不知道 series id 的问题。

输入参数：

```text
query: str
limit: int = 10
order_by: FredSearchOrderBy | None = None
sort_order: SortOrder = SortOrder.asc
filter_variable: FredSearchFilterVariable | None = None
filter_value: str | None = None
tag_names: str | None = None
```

FRED endpoint:

```text
/fred/series/search
```

返回字段建议：

```json
{
  "ok": true,
  "data": [
    {
      "id": "FEDFUNDS",
      "title": "Federal Funds Effective Rate",
      "frequency": "Monthly",
      "units": "Percent",
      "seasonal_adjustment": "Not Seasonally Adjusted",
      "observation_start": "1954-07-01",
      "observation_end": "2026-04-01",
      "last_updated": "2026-05-01 15:18:02-05"
    }
  ],
  "meta": {
    "source": "FRED",
    "endpoint": "series/search",
    "cached": false,
    "fetched_at": "2026-05-13T12:00:00Z"
  },
  "request": {
    "query": "federal funds rate",
    "limit": 10
  },
  "warnings": []
}
```

### 8.2 `fred_get_series`

用途：获取单个 FRED series 的元数据。

输入参数：

```text
series_id: str
```

FRED endpoint:

```text
/fred/series
```

返回字段建议：

```json
{
  "ok": true,
  "data": {
    "id": "FEDFUNDS",
    "title": "Federal Funds Effective Rate",
    "frequency": "Monthly",
    "units": "Percent",
    "seasonal_adjustment": "Not Seasonally Adjusted",
    "observation_start": "1954-07-01",
    "observation_end": "2026-04-01",
    "last_updated": "2026-05-01 15:18:02-05",
    "notes": "..."
  },
  "meta": {
    "source": "FRED",
    "endpoint": "series",
    "cached": false,
    "fetched_at": "2026-05-13T12:00:00Z"
  },
  "request": {
    "series_id": "FEDFUNDS"
  },
  "warnings": []
}
```

### 8.3 `fred_get_observations`

用途：获取时间序列观测值。

输入参数：

```text
series_id: str
observation_start: str | None = None
observation_end: str | None = None
realtime_start: str | None = None
realtime_end: str | None = None
units: FredUnits = FredUnits.lin
frequency: FredFrequency | None = None
aggregation_method: FredAggregationMethod | None = None
sort_order: SortOrder = SortOrder.asc
limit: int = 1000
offset: int = 0
```

实现签名建议：

```python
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
    limit: int = 1000,
    offset: int = 0,
) -> FredObservationResponse:
    ...
```

限制规则：

- 默认 `limit=1000`，避免无意中把长时间序列塞进 MCP tool response。
- 硬上限 `max_limit=5000`。
- `limit > 5000` 时返回 `ok=false`，错误码建议为 `FRED_LIMIT_TOO_LARGE`，`retryable=false`。
- 如果用户需要全量历史数据，后续应通过 resource、artifact 或分页工具处理，而不是直接返回完整 tool response。

FRED endpoint:

```text
/fred/series/observations
```

参数说明：

- `units`: FRED 支持 `lin`, `chg`, `ch1`, `pch`, `pc1`, `pca`, `cch`, `cca`, `log` 等转换。
- `frequency`: 可用于把高频数据聚合为低频数据，例如日频到月频。
- `aggregation_method`: 常见值包括 `avg`, `sum`, `eop`。
- `realtime_start` 和 `realtime_end`: 用于查询历史发布版本或修订视角。

返回字段建议：

```json
{
  "ok": true,
  "data": {
    "count": 76,
    "observations": [
      {
        "date": "2020-01-01",
        "value": 1.55,
        "realtime_start": "2026-05-13",
        "realtime_end": "2026-05-13"
      }
    ]
  },
  "meta": {
    "source": "FRED",
    "endpoint": "series/observations",
    "cached": false,
    "fetched_at": "2026-05-13T12:00:00Z"
  },
  "request": {
    "series_id": "FEDFUNDS",
    "observation_start": "2020-01-01",
    "units": "lin",
    "limit": 1000,
    "offset": 0
  },
  "warnings": []
}
```

规范化规则：

- FRED 缺失值 `"."` 转换为 `null`。
- 可解析数值转换为 `float`。
- 日期保留 `YYYY-MM-DD` 字符串。
- 保留 `realtime_start` 和 `realtime_end`，避免丢失修订信息。

### 8.4 `fred_get_latest_observation`

用途：获取单个 series 的最新有效观测值。

输入参数：

```text
series_id: str
units: FredUnits = FredUnits.lin
```

内部策略：

- 调用 `/fred/series/observations`。
- 默认查询最近 10 条 observations：`sort_order=desc`、`limit=10`。
- 从最近 10 条里选择第一条 `value != null` 的观测值。
- 如果最近 10 条均为空，再降级查询最近 50 条：`sort_order=desc`、`limit=50`。
- 最多扩展一次，仍无有效值则返回 `FredNoValidObservationError`。
- 不应在遇到连续缺失值时用 `limit=1` 循环请求 FRED API，避免请求过多、变慢或触发限制。

返回字段建议：

```json
{
  "ok": true,
  "data": {
    "date": "2026-04-01",
    "value": 4.33,
    "realtime_start": "2026-05-13",
    "realtime_end": "2026-05-13"
  },
  "meta": {
    "source": "FRED",
    "endpoint": "series/observations",
    "cached": false,
    "fetched_at": "2026-05-13T12:00:00Z"
  },
  "request": {
    "series_id": "FEDFUNDS",
    "units": "lin",
    "sort_order": "desc",
    "limit": 10
  },
  "warnings": []
}
```

### 8.5 `fred_get_vintage_dates`

用途：获取某个 series 的历史修订日期。

输入参数：

```text
series_id: str
```

FRED endpoint:

```text
/fred/series/vintagedates
```

使用场景：

- 比较实时发布数据和当前修订后数据。
- 分析宏观数据回测中的 look-ahead bias。

### 8.6 `fred_get_canonical_indicators`

用途：返回服务内置的 canonical macro indicator catalog。

设计原因：

用户通常不会直接说 FRED series id，例如 `FEDFUNDS`、`UNRATE`、`CPIAUCSL`。他们更常说：

```text
看一下美国当前利率、通胀、失业率情况
```

如果每次都让 ReAct loop 先调用 `fred_search_series`，再由模型判断哪个 series 更权威，结果会不稳定，也会增加 tool call 成本。因此服务端应内置一个小而明确的 canonical catalog，把高频宏观概念映射到默认权威 series。

初始 catalog：

```python
CANONICAL_SERIES = {
    "policy_rate": "FEDFUNDS",
    "unemployment_rate": "UNRATE",
    "cpi": "CPIAUCSL",
    "real_gdp": "GDPC1",
    "gdp": "GDP",
    "ten_year_treasury_yield": "DGS10",
    "m2": "M2SL",
}
```

输入参数：

```text
include_metadata: bool = true
```

返回字段建议：

```json
{
  "ok": true,
  "data": [
    {
      "key": "policy_rate",
      "series_id": "FEDFUNDS",
      "title": "Federal Funds Effective Rate",
      "default_units": "lin",
      "description": "Default policy-rate proxy for broad U.S. macro snapshots."
    },
    {
      "key": "unemployment_rate",
      "series_id": "UNRATE",
      "title": "Unemployment Rate",
      "default_units": "lin",
      "description": "Default headline U.S. unemployment-rate series."
    }
  ],
  "meta": {
    "source": "FRED",
    "endpoint": "canonical/catalog",
    "cached": false,
    "fetched_at": "2026-05-13T12:00:00Z"
  },
  "request": {
    "include_metadata": true
  },
  "warnings": []
}
```

约束：

- catalog 必须小而保守，避免把有争议的概念强行 canonical 化。
- 每个 key 必须有说明，解释它为什么是默认选择。
- 不应移除 `fred_search_series`，因为长尾指标仍然需要搜索。
- 后续可支持别名，例如 `interest_rate -> policy_rate`、`inflation -> cpi`。

### 8.7 `fred_get_macro_snapshot`

用途：一次性获取一组 canonical macro indicators 的最新值或指定区间观测值。

这个 tool 是对 `fred_get_series` 和 `fred_get_observations` 的服务端组合封装，主要用于稳定回答高频宏观概览问题。

输入参数：

```text
indicators: list[str] | None = None
start_date: str | None = None
end_date: str | None = None
units: FredUnits = FredUnits.lin
include_metadata: bool = true
latest_only: bool = true
```

参数规则：

- `indicators` 为空时，默认返回核心集合：`policy_rate`、`unemployment_rate`、`cpi`、`real_gdp`、`ten_year_treasury_yield`。
- `indicators` 只接受 canonical key，不直接接受任意 series id。
- 如需任意 series id，调用方应使用 `fred_get_observations`。
- `latest_only=true` 时返回每个指标最近一个非空观测值。
- `latest_only=false` 时按 `start_date` 和 `end_date` 返回区间数据。
- 如果某个指标查询失败，应在该指标对象内返回错误，不应导致整个 snapshot 失败。

返回字段建议：

```json
{
  "ok": true,
  "data": [
    {
      "key": "policy_rate",
      "series_id": "FEDFUNDS",
      "title": "Federal Funds Effective Rate",
      "frequency": "Monthly",
      "units": "Percent",
      "seasonal_adjustment": "Not Seasonally Adjusted",
      "latest": {
        "date": "2026-04-01",
        "value": 4.33,
        "realtime_start": "2026-05-13",
        "realtime_end": "2026-05-13"
      }
    },
    {
      "key": "unemployment_rate",
      "series_id": "UNRATE",
      "title": "Unemployment Rate",
      "frequency": "Monthly",
      "units": "Percent",
      "seasonal_adjustment": "Seasonally Adjusted",
      "latest": {
        "date": "2026-04-01",
        "value": 3.9,
        "realtime_start": "2026-05-13",
        "realtime_end": "2026-05-13"
      }
    }
  ],
  "meta": {
    "source": "FRED",
    "endpoint": "canonical/macro_snapshot",
    "cached": false,
    "fetched_at": "2026-05-13T12:00:00Z"
  },
  "request": {
    "indicators": ["policy_rate", "unemployment_rate", "cpi"],
    "latest_only": true,
    "units": "lin"
  },
  "warnings": [
    "cpi returns an index level, not an inflation rate."
  ]
}
```

实现建议：

- `fred_get_macro_snapshot` 不应直接硬编码复杂业务逻辑，只负责解析 canonical key、并发调用底层 FRED client、组装统一响应。
- 默认不要返回过长时间序列；如果 `latest_only=false` 且未提供 `start_date`，应拒绝请求或使用保守默认窗口。
- 对 GDP、real GDP 等低频指标，响应里必须暴露频率，避免模型误读为月度数据。
- 对 CPI，默认返回 index level。通胀率可以后续新增 `inflation_rate` canonical key，避免把 CPI index 和 inflation rate 混淆。

## 9. Resources 和 Prompts 设计

第一版只实现 tools。

resources 在 Jarvis 支持 MCP resource 发现和注入后再实现。候选 resources：

```text
fred://series/{series_id}/metadata
fred://series/{series_id}/observations
```

prompts 在 DeepResearch Skill 需要标准宏观分析模板时再实现。候选 prompt：

```text
analyze_fred_series(series_id, start_date, end_date, analysis_type)
```

该 prompt 应要求模型：

- 先查询 series 元数据。
- 再查询观测值。
- 明确单位、频率、季调方式。
- 明确数据起止日期和最后更新时间。
- 区分历史数据、最新观测值和实时市场报价。
- 不输出投资建议，除非上层应用明确允许。

## 10. FRED Client 设计

`FredClient` 建议提供以下方法：

```python
class FredClient:
    async def search_series(self, *, query: str, **params) -> dict: ...
    async def get_series(self, *, series_id: str) -> dict: ...
    async def get_observations(self, *, series_id: str, **params) -> dict: ...
    async def get_vintage_dates(self, *, series_id: str) -> dict: ...
```

HTTP 规则：

- 使用 `httpx.AsyncClient`。
- 统一 base URL: `https://api.stlouisfed.org/fred`。
- 每次请求注入 `api_key` 和 `file_type=json`。
- 对 `429` 和 `5xx` 做有限重试。
- 对 `4xx` 返回清晰的用户可读错误。
- 对网络超时返回明确错误。

缓存规则：

- series search: TTL 7 天。
- series metadata: TTL 30 天。
- observations: TTL 6 小时到 1 天。
- latest observation: TTL 1 小时。
- vintage dates: TTL 7 天。
- 第一版缓存仅进程内有效。
- observations 的 cache key 必须包含 `series_id`、`observation_start`、`observation_end`、`realtime_start`、`realtime_end`、`units`、`frequency`、`aggregation_method`、`sort_order`、`limit`、`offset`。

## 11. 错误处理

统一错误类型：

```text
FredConfigError
FredRequestError
FredRateLimitError
FredNotFoundError
FredNoValidObservationError
FredResponseError
```

错误映射：

- 缺少 `FRED_API_KEY`: `FredConfigError`
- HTTP 400/404: `FredRequestError` 或 `FredNotFoundError`
- HTTP 429: `FredRateLimitError`
- HTTP 5xx: `FredRequestError`
- latest 查询在最大扩展窗口内没有有效值: `FredNoValidObservationError`
- JSON 结构不符合预期: `FredResponseError`

返回给 MCP 客户端的错误信息应包含：

- 出错 endpoint。
- 关键请求参数。
- 简短原因。
- 不包含 API key。
- 是否可重试，即 envelope 中的 `error.retryable`。

## 12. 数据安全和边界

- 不记录完整 URL，避免泄露 `api_key`。
- 日志中只记录 endpoint 和脱敏参数。
- MCP tools 只做数据查询，不做投资建议。
- 返回结果需要在 `meta.source` 标明 `FRED`。
- 对 latest 结果明确这是 FRED 最新发布数据，不是实时行情。

## 13. 测试计划

单元测试：

- 配置读取：缺少 API key、默认值、非法 timeout。
- 请求构造：确认 `api_key`、`file_type=json` 被加入请求。
- observations 规范化：`"."` 转 `None`，数字字符串转 `float`。
- 错误映射：400、404、429、500、timeout。
- latest 查询：先查最近 10 条，找不到有效值时扩展到 50 条，仍无有效值时返回 `FredNoValidObservationError`。
- limit 校验：默认 `1000`，超过 `5000` 时返回 `FRED_LIMIT_TOO_LARGE`。

工具层测试：

- 所有 tools 返回统一 envelope，包含 `ok`、`data` 或 `error`、`meta`、`request`、`warnings`。
- `fred_get_series` 正确提取单个 series。
- `fred_get_observations` 正确传递日期、单位、频率等参数。
- `fred_get_latest_observation` 正确返回最新非空值。

Tool schema snapshot 测试：

- 文件建议：`tests/test_mcp_tool_schema_snapshot.py`。
- 列出已注册 tools。
- 校验 tool name。
- 校验 description。
- 校验 input schema。
- 校验 required fields。
- 校验 enum values。
- 校验默认值，例如 `limit=1000`、`offset=0`、`units=lin`。

该测试对 Jarvis 很重要，因为 ReActLoop 依赖 tool schema 做工具选择。参数名、枚举、默认值变化都可能改变模型行为。

集成测试：

- 默认不跑真实 FRED API。
- 通过环境变量控制：

```text
RUN_FRED_INTEGRATION_TESTS=1
```

只有显式开启时才访问真实网络。

## 14. 实施计划

P0：基础可用

- 增加依赖。
- 创建 `fred_mcp` 包。
- 实现配置读取。
- 实现 `FredClient`。
- 实现统一 envelope。
- 实现枚举参数模型。
- 实现 `fred_search_series`。
- 实现 `fred_get_series`。
- 实现 `fred_get_observations`。
- 实现 `fred_get_latest_observation`。
- 补 README 启动方式和 MCP 客户端配置示例。

P1：宏观查询和修订能力

- 实现 `fred_get_canonical_indicators`。
- 实现 `fred_get_macro_snapshot`。
- 实现 `fred_get_vintage_dates`。
- 增加内存缓存。
- 增加错误类型和测试。
- 增加 tool schema snapshot 测试。

P2：分析增强

- 增加 `fred_compare_series`。
- 增加 `fred_calculate_change`。
- 在 Jarvis 支持 resource 发现和注入后增加 resources。
- 在 DeepResearch Skill 需要标准宏观分析模板时增加 prompts。
- 增加更完整的集成测试。

## 15. 推荐默认 Tool 集合

第一版最小可交付集合：

```text
fred_search_series
fred_get_series
fred_get_observations
fred_get_latest_observation
```

P1 增加：

```text
fred_get_canonical_indicators
fred_get_macro_snapshot
fred_get_vintage_dates
```

这个集合已经能覆盖大多数 MCP 客户端中的自然语言金融数据查询：

- “美国联邦基金利率最近是多少？”
- “查一下 CPI 从 2020 年以来的数据。”
- “搜索和 unemployment rate 相关的 FRED 指标。”
- “给我 FEDFUNDS 这个序列的单位、频率和更新时间。”
- “看一下美国当前利率、通胀、失业率情况。”

## 16. 主要风险

- FRED 数据不是实时行情，不能当作实时市场价格。
- 不同 series 的频率、单位、季调方式不同，LLM 分析时必须先读取元数据。
- FRED 存在历史修订，回测和历史分析需要使用 vintage/realtime 参数。
- 返回过长时间序列可能超过 MCP 客户端上下文，需要限制默认 `limit` 或提供摘要工具。
- CPI 是价格指数，不等同于通胀率；如果要表达通胀率，需要明确转换方式或单独定义 canonical 指标。

## 17. 待确认问题

- MCP transport 第一版是否只支持 stdio，还是同时支持 HTTP/SSE。
- 是否需要内置常用 series 别名，例如 `fed_funds_rate -> FEDFUNDS`。
- 是否需要做多 series 对齐和比较工具。
- 是否需要输出 pandas-friendly 的紧凑格式。
- `fred_get_macro_snapshot` 默认核心集合是否包含 GDP/M2，还是只返回更高频的利率、失业率、CPI、10 年期国债收益率。
