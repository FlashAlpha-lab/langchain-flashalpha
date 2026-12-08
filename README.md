# langchain-flashalpha

LangChain tools for the [FlashAlpha](https://flashalpha.com) options analytics API.
They give an agent options dealer positioning for US stocks, ETFs and indexes:
GEX, DEX, VEX and CHEX by strike, key levels (call wall, put wall, gamma flip),
max pain, expected move, 0DTE analytics, volatility and a screener. Every call
returns analytics computed on demand from live options data.

The tools are read-only and wrap the official
[`flashalpha`](https://pypi.org/project/flashalpha/) Python SDK.

## Installation

```bash
pip install -U langchain-flashalpha
```

## Credentials

Get an API key at [flashalpha.com](https://flashalpha.com), then set it as an
environment variable:

```bash
export FLASHALPHA_API_KEY="your-api-key"
```

You can also pass the key to a tool or the toolkit: `FlashAlphaToolkit(api_key="...")`.

## Quickstart

```python
from langchain_flashalpha import FlashAlphaKeyLevelsTool

tool = FlashAlphaKeyLevelsTool()
print(tool.invoke({"symbol": "SPY"}))
```

The result is compact JSON with the current price, gamma flip, call wall, put
wall and the other key levels.

## Use with an agent

`FlashAlphaToolkit` returns all eight tools with one shared API client. Any chat
model that supports tool calling works. This example uses Claude:

```python
# pip install -U langchain "langchain[anthropic]"
from langchain.agents import create_agent
from langchain_flashalpha import FlashAlphaToolkit

toolkit = FlashAlphaToolkit()
agent = create_agent(model="claude-sonnet-4-6", tools=toolkit.get_tools())

result = agent.invoke(
    {
        "messages": [
            {
                "role": "user",
                "content": "Are dealers long or short gamma on SPY, and where are "
                "the call wall and put wall?",
            }
        ]
    }
)
print(result["messages"][-1].content)
```

To give an agent only some of the tools, pass a list of tool instances instead:

```python
from langchain_flashalpha import FlashAlphaExpectedMoveTool, FlashAlphaMaxPainTool

tools = [FlashAlphaExpectedMoveTool(), FlashAlphaMaxPainTool()]
```

## Tools

| Class | Tool name | What it returns | SDK method | Minimum plan |
| :--- | :--- | :--- | :--- | :--- |
| `FlashAlphaExposureByStrikeTool` | `flashalpha_exposure_by_strike` | GEX, DEX, VEX or CHEX by strike, chain total, gamma flip (GEX) | `gex`, `dex`, `vex`, `chex` | GEX: Free with an expiration, Growth for the full chain. DEX, VEX, CHEX: Basic |
| `FlashAlphaKeyLevelsTool` | `flashalpha_key_levels` | Gamma flip, call wall, put wall, max positive and negative gamma strikes, highest open interest strike, 0DTE magnet | `exposure_levels` | Free |
| `FlashAlphaExposureSummaryTool` | `flashalpha_exposure_summary` | Net GEX, DEX, VEX and CHEX, gamma regime, interpretation, dealer hedging estimates for a 1% move, 0DTE share | `exposure_summary` | Growth |
| `FlashAlphaExpectedMoveTool` | `flashalpha_expected_move` | Implied move per expiry in dollars and percent, ATM implied volatility, lower and upper bounds | `expected_move` | Basic |
| `FlashAlphaZeroDteTool` | `flashalpha_zero_dte` | Same-day expiry regime, remaining expected move, pin risk, hedging, decay, walls, liquidity, per-strike table | `zero_dte` | Growth |
| `FlashAlphaVolatilityTool` | `flashalpha_volatility` | Realized volatility, ATM implied volatility, IV minus RV, skew, term structure, put/call ratios, liquidity | `volatility` | Growth |
| `FlashAlphaMaxPainTool` | `flashalpha_max_pain` | Max pain strike, distance from price, pain curve, open interest by strike, dealer alignment, pin probability | `max_pain` | Basic |
| `FlashAlphaScreenerTool` | `flashalpha_screener` | Symbols that match filter conditions, ranked by a field of your choice | `screener` | Growth |

Index symbols such as SPX need the Basic plan or higher. Each tool returns the
API's message, including the required plan, when a key's plan does not include
an endpoint, so the agent can explain it to the user.

### Tool arguments

- `flashalpha_exposure_by_strike`: `symbol`, `greek` (`gex`, `dex`, `vex` or `chex`, default `gex`), optional `expiration` (`YYYY-MM-DD`), optional `min_oi` (GEX only), `max_strikes` (default 30).
- `flashalpha_key_levels`, `flashalpha_exposure_summary`, `flashalpha_volatility`: `symbol`.
- `flashalpha_expected_move`: `symbol`, optional `expiry`.
- `flashalpha_zero_dte`: `symbol`, `strike_range` (0.001 to 0.10 of spot, default 0.01), optional `expiry`.
- `flashalpha_max_pain`: `symbol`, optional `expiration`, `max_strikes` (default 30).
- `flashalpha_screener`: `conditions` (each with `field`, `operator` and `value`), `match` (`all` or `any`), optional `sort_by` and `sort_direction`, optional `fields`, `limit` (1 to 50, default 10).

Screener example:

```python
from langchain_flashalpha import FlashAlphaScreenerTool

screener = FlashAlphaScreenerTool()
screener.invoke(
    {
        "conditions": [
            {"field": "regime", "operator": "eq", "value": "negative_gamma"},
            {"field": "atm_iv", "operator": "gte", "value": 40},
        ],
        "sort_by": "atm_iv",
        "limit": 5,
    }
)
```

Operators: `eq`, `neq`, `gt`, `gte`, `lt`, `lte`, `between`, `in`, `is_null`,
`is_not_null`. See the [screener reference](https://flashalpha.com/docs/lab-api-screener)
for every field.

## Output

Each tool returns the API response as compact JSON. Per-strike tables keep the
`max_strikes` strikes closest to the current price, sorted by strike. A
`<table>_total` field, for example `strikes_total`, gives the number of strikes
before that limit.

## Errors

API errors (plan restrictions, unknown symbols, rate limits) are returned to
the model as text, because `handle_tool_error` defaults to `True`. Set
`handle_tool_error=False` on a tool to raise `langchain_core.tools.ToolException`
instead.

## Async

All tools support `ainvoke`. The `flashalpha` SDK is synchronous, so async calls
run the request in a worker thread and do not block the event loop.

## Development

```bash
make test               # unit tests, outbound network blocked
make integration_test   # live tests, needs FLASHALPHA_API_KEY, one call per tool
make lint
make type
make build
```

The unit tests include the LangChain standard tests from `langchain-tests`
(`ToolsUnitTests` and `ToolsIntegrationTests`) for every tool.

## Links

- FlashAlpha: [flashalpha.com](https://flashalpha.com)
- API documentation: [flashalpha.com/docs](https://flashalpha.com/docs)
- Python SDK: [flashalpha on PyPI](https://pypi.org/project/flashalpha/)

## License

MIT
