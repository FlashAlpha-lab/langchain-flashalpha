"""LangChain tools for the FlashAlpha options analytics API.

Each tool wraps one method of the official `flashalpha` Python SDK and returns
the API response as compact JSON. The tools are read-only.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

from langchain_core.callbacks import CallbackManagerForToolRun
from langchain_core.tools import BaseTool, ToolException
from langchain_core.utils import secret_from_env
from pydantic import BaseModel, Field, SecretStr, field_validator, model_validator
from typing_extensions import Self

from langchain_flashalpha._utilities import (
    API_KEY_ENV_VAR,
    call_api,
    create_client,
    nearest_strikes,
    to_tool_output,
)

_DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
_SYMBOL_DESCRIPTION = (
    "Underlying ticker symbol of a US stock, ETF or index, for example SPY, QQQ, "
    "SPX, AAPL or TSLA."
)


# ---------------------------------------------------------------------------
# Input schemas
# ---------------------------------------------------------------------------


class _SymbolInput(BaseModel):
    symbol: str = Field(description=_SYMBOL_DESCRIPTION)

    @field_validator("symbol")
    @classmethod
    def _normalize_symbol(cls, v: str) -> str:
        v = v.strip().upper()
        if not v:
            msg = "symbol must not be empty"
            raise ValueError(msg)
        return v


class FlashAlphaSymbolInput(_SymbolInput):
    """Input for tools that take only a symbol."""


class FlashAlphaExposureByStrikeInput(_SymbolInput):
    """Input for `FlashAlphaExposureByStrikeTool`."""

    greek: Literal["gex", "dex", "vex", "chex"] = Field(
        default="gex",
        description=(
            "Which exposure to return: gex = gamma exposure, dex = delta "
            "exposure, vex = vanna exposure, chex = charm exposure."
        ),
    )
    expiration: str | None = Field(
        default=None,
        pattern=_DATE_PATTERN,
        description=(
            "Optional expiry date (YYYY-MM-DD) to limit the result to one "
            "expiration. Omit to use the full option chain."
        ),
    )
    min_oi: int | None = Field(
        default=None,
        ge=0,
        description=("Optional minimum open interest per strike. Applies to gex only."),
    )
    max_strikes: int = Field(
        default=30,
        ge=1,
        le=500,
        description=(
            "Maximum number of strikes to return, keeping the strikes closest "
            "to the current price."
        ),
    )


class FlashAlphaExpectedMoveInput(_SymbolInput):
    """Input for `FlashAlphaExpectedMoveTool`."""

    expiry: str | None = Field(
        default=None,
        pattern=_DATE_PATTERN,
        description=(
            "Optional expiry date (YYYY-MM-DD). Omit to get every upcoming expiry."
        ),
    )


class FlashAlphaZeroDteInput(_SymbolInput):
    """Input for `FlashAlphaZeroDteTool`."""

    strike_range: float = Field(
        default=0.01,
        ge=0.001,
        le=0.10,
        description=(
            "Width of the per-strike table as a fraction of spot, from 0.001 to "
            "0.10. Default 0.01 = strikes within 1% of spot. Totals, walls and "
            "pin risk always use the full chain."
        ),
    )
    expiry: str | None = Field(
        default=None,
        pattern=_DATE_PATTERN,
        description=(
            "Optional expiry date (YYYY-MM-DD) to analyze a later short-dated "
            "expiry. Omit for today's expiry."
        ),
    )


class FlashAlphaMaxPainInput(_SymbolInput):
    """Input for `FlashAlphaMaxPainTool`."""

    expiration: str | None = Field(
        default=None,
        pattern=_DATE_PATTERN,
        description=(
            "Optional expiry date (YYYY-MM-DD) for single-expiry max pain. Omit "
            "for the full chain plus a max pain value per expiry."
        ),
    )
    max_strikes: int = Field(
        default=30,
        ge=1,
        le=500,
        description=(
            "Maximum number of strikes to return in the pain curve and open "
            "interest tables, keeping the strikes closest to the current price."
        ),
    )


class FlashAlphaScreenerCondition(BaseModel):
    """One filter condition for `FlashAlphaScreenerTool`."""

    field: str = Field(description="Screener field name, for example atm_iv.")
    operator: Literal[
        "eq", "neq", "gt", "gte", "lt", "lte", "between", "in", "is_null", "is_not_null"
    ] = Field(description="Comparison operator.")
    value: float | str | list[float] | list[str] | None = Field(
        default=None,
        description=(
            "Value to compare with. Use [low, high] for between, a list for in, "
            "and omit for is_null and is_not_null."
        ),
    )


class FlashAlphaScreenerInput(BaseModel):
    """Input for `FlashAlphaScreenerTool`."""

    conditions: list[FlashAlphaScreenerCondition] = Field(
        default_factory=list,
        max_length=20,
        description="Filter conditions. Leave empty to rank the whole universe.",
    )
    match: Literal["all", "any"] = Field(
        default="all",
        description="all = every condition must hold (AND), any = at least one (OR).",
    )
    sort_by: str | None = Field(
        default=None, description="Optional field to sort the results by."
    )
    sort_direction: Literal["asc", "desc"] = Field(
        default="desc", description="Sort direction for sort_by."
    )
    fields: list[str] | None = Field(
        default=None,
        description=(
            "Optional fields to return for each symbol. Omit to return symbol, "
            "price, regime, net_gex, gamma_flip, call_wall, put_wall, atm_iv, "
            "rv_20d plus any field used in conditions or sort_by."
        ),
    )
    limit: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Maximum number of symbols to return (1 to 50).",
    )


# ---------------------------------------------------------------------------
# Base tool
# ---------------------------------------------------------------------------


class FlashAlphaBaseTool(BaseTool):
    """Base class for FlashAlpha tools.

    Holds the API key and the `flashalpha` SDK client. API errors such as a
    plan restriction are returned to the model as text instead of raising,
    because `handle_tool_error` defaults to `True`. Set it to `False` to
    raise `ToolException` instead.

    The SDK is synchronous. Async calls (`ainvoke`) run the request in a
    worker thread, so they do not block the event loop.
    """

    api_key: SecretStr | None = Field(
        default_factory=secret_from_env(API_KEY_ENV_VAR, default=None)
    )
    """FlashAlpha API key. Read from `FLASHALPHA_API_KEY` if not passed."""

    base_url: str | None = None
    """Optional API base URL override. Leave unset to use the SDK default."""

    timeout: float = 30
    """Request timeout in seconds."""

    client: Any = Field(default=None, exclude=True, repr=False)
    """`flashalpha.FlashAlpha` client. Created from `api_key` when not passed."""

    handle_tool_error: bool | str | Callable[[ToolException], str] | None = True

    @model_validator(mode="after")
    def _init_client(self) -> Self:
        if self.client is None:
            self.client = create_client(
                self.api_key, base_url=self.base_url, timeout=self.timeout
            )
        return self


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------


class FlashAlphaExposureByStrikeTool(FlashAlphaBaseTool):
    """Dealer exposure by strike: GEX, DEX, VEX or CHEX.

    Wraps `FlashAlpha.gex`, `FlashAlpha.dex`, `FlashAlpha.vex` and
    `FlashAlpha.chex`.

    Setup:
        ```bash
        pip install -U "git+https://github.com/FlashAlpha-lab/langchain-flashalpha.git"
        export FLASHALPHA_API_KEY="your-api-key"
        ```

    Instantiation:
        ```python
        from langchain_flashalpha import FlashAlphaExposureByStrikeTool

        tool = FlashAlphaExposureByStrikeTool()
        ```

    Invocation:
        ```python
        tool.invoke({"symbol": "SPY", "greek": "gex", "max_strikes": 20})
        ```
    """

    name: str = "flashalpha_exposure_by_strike"
    description: str = (
        "Get dealer options exposure broken down by strike for one symbol. "
        "Choose greek: gex (gamma exposure), dex (delta exposure), vex (vanna "
        "exposure) or chex (charm exposure). Returns the underlying price, the "
        "chain total for that greek (for gex also the gamma flip and a regime "
        "label) and a per-strike table of call, put and net exposure (for gex "
        "also open interest and volume), limited to the strikes closest to the "
        "current price. Use it to see where dealer exposure is concentrated "
        "across strikes. For only the headline levels (call wall, put wall, "
        "gamma flip) use flashalpha_key_levels."
    )
    args_schema: type[BaseModel] = FlashAlphaExposureByStrikeInput

    def _run(
        self,
        symbol: str,
        greek: Literal["gex", "dex", "vex", "chex"] = "gex",
        expiration: str | None = None,
        min_oi: int | None = None,
        max_strikes: int = 30,
        run_manager: CallbackManagerForToolRun | None = None,
    ) -> str:
        if greek == "gex":
            data = call_api(
                self.client.gex, symbol, expiration=expiration, min_oi=min_oi
            )
        else:
            # dex, vex and chex share one signature in the SDK.
            data = call_api(getattr(self.client, greek), symbol, expiration=expiration)
        return to_tool_output(nearest_strikes(data, ("strikes",), max_strikes))


class FlashAlphaKeyLevelsTool(FlashAlphaBaseTool):
    """Key dealer-positioning levels. Wraps `FlashAlpha.exposure_levels`.

    Instantiation:
        ```python
        from langchain_flashalpha import FlashAlphaKeyLevelsTool

        tool = FlashAlphaKeyLevelsTool()
        ```

    Invocation:
        ```python
        tool.invoke({"symbol": "SPY"})
        ```
    """

    name: str = "flashalpha_key_levels"
    description: str = (
        "Get the key price levels from options dealer positioning for one "
        "symbol: gamma flip (price where net dealer gamma changes sign), call "
        "wall (resistance), put wall (support), the strikes with the largest "
        "positive and negative net gamma, the highest open interest strike and "
        "the same-day (0DTE) magnet strike, plus the current price. Use it for "
        "support and resistance questions. For max pain use flashalpha_max_pain."
    )
    args_schema: type[BaseModel] = FlashAlphaSymbolInput

    def _run(
        self, symbol: str, run_manager: CallbackManagerForToolRun | None = None
    ) -> str:
        return to_tool_output(call_api(self.client.exposure_levels, symbol))


class FlashAlphaExposureSummaryTool(FlashAlphaBaseTool):
    """Exposure summary. Wraps `FlashAlpha.exposure_summary`.

    Instantiation:
        ```python
        from langchain_flashalpha import FlashAlphaExposureSummaryTool

        tool = FlashAlphaExposureSummaryTool()
        ```

    Invocation:
        ```python
        tool.invoke({"symbol": "QQQ"})
        ```
    """

    name: str = "flashalpha_exposure_summary"
    description: str = (
        "Get a one-call summary of options dealer positioning for one symbol: "
        "net GEX, DEX, VEX and CHEX totals, the gamma regime (for example "
        "positive_gamma or negative_gamma), the gamma flip, a plain-text "
        "interpretation of the gamma, vanna and charm readings, estimated "
        "dealer hedging (shares, direction and notional) for a 1% move up or "
        "down, and how much of the gamma comes from same-day (0DTE) options. "
        "Use it for questions such as 'are dealers long or short gamma on SPY'."
    )
    args_schema: type[BaseModel] = FlashAlphaSymbolInput

    def _run(
        self, symbol: str, run_manager: CallbackManagerForToolRun | None = None
    ) -> str:
        return to_tool_output(call_api(self.client.exposure_summary, symbol))


class FlashAlphaExpectedMoveTool(FlashAlphaBaseTool):
    """Options-implied expected move. Wraps `FlashAlpha.expected_move`.

    Instantiation:
        ```python
        from langchain_flashalpha import FlashAlphaExpectedMoveTool

        tool = FlashAlphaExpectedMoveTool()
        ```

    Invocation:
        ```python
        tool.invoke({"symbol": "AAPL"})
        ```
    """

    name: str = "flashalpha_expected_move"
    description: str = (
        "Get the options-implied expected move for one symbol for each upcoming "
        "expiry, or for one expiry if given. Each row has the expiry, days to "
        "expiry, at-the-money implied volatility (as a decimal), the one "
        "standard deviation move in dollars and in percent of the price, and "
        "the implied lower and upper price bounds. Use it for questions such as "
        "'how much could TSLA move by Friday'."
    )
    args_schema: type[BaseModel] = FlashAlphaExpectedMoveInput

    def _run(
        self,
        symbol: str,
        expiry: str | None = None,
        run_manager: CallbackManagerForToolRun | None = None,
    ) -> str:
        return to_tool_output(
            call_api(self.client.expected_move, symbol, expiry=expiry)
        )


class FlashAlphaZeroDteTool(FlashAlphaBaseTool):
    """Same-day expiry (0DTE) analytics. Wraps `FlashAlpha.zero_dte`.

    Instantiation:
        ```python
        from langchain_flashalpha import FlashAlphaZeroDteTool

        tool = FlashAlphaZeroDteTool()
        ```

    Invocation:
        ```python
        tool.invoke({"symbol": "SPX", "strike_range": 0.02})
        ```
    """

    name: str = "flashalpha_zero_dte"
    description: str = (
        "Get same-day expiry (0DTE) options analytics for one symbol: hours to "
        "the close, the 0DTE gamma regime and distance to the gamma flip, the "
        "remaining expected move and at-the-money straddle price, a pin risk "
        "score (0 to 100) with max pain and the magnet strike, dealer hedging "
        "estimates for small moves, theta decay per hour, volatility context, "
        "volume and flow, call and put walls, liquidity, and a per-strike table "
        "near the current price. If the symbol has no expiry today the result "
        "says so and gives the next expiry. Use it for intraday 0DTE questions."
    )
    args_schema: type[BaseModel] = FlashAlphaZeroDteInput

    def _run(
        self,
        symbol: str,
        strike_range: float = 0.01,
        expiry: str | None = None,
        run_manager: CallbackManagerForToolRun | None = None,
    ) -> str:
        return to_tool_output(
            call_api(
                self.client.zero_dte, symbol, strike_range=strike_range, expiry=expiry
            )
        )


class FlashAlphaVolatilityTool(FlashAlphaBaseTool):
    """Volatility analysis. Wraps `FlashAlpha.volatility`.

    Instantiation:
        ```python
        from langchain_flashalpha import FlashAlphaVolatilityTool

        tool = FlashAlphaVolatilityTool()
        ```

    Invocation:
        ```python
        tool.invoke({"symbol": "NVDA"})
        ```
    """

    name: str = "flashalpha_volatility"
    description: str = (
        "Get a volatility analysis for one symbol: realized volatility over 5 to "
        "60 days, at-the-money implied volatility, implied minus realized "
        "volatility spreads with an assessment, skew by expiry, the implied "
        "volatility term structure (slopes and a contango or backwardation "
        "state), gamma and theta by days to expiry, put/call ratios, open "
        "interest concentration, hedging scenarios and bid-ask liquidity. Use "
        "it for implied versus realized volatility, skew or term structure "
        "questions."
    )
    args_schema: type[BaseModel] = FlashAlphaSymbolInput

    def _run(
        self, symbol: str, run_manager: CallbackManagerForToolRun | None = None
    ) -> str:
        data = call_api(self.client.volatility, symbol)
        # historical_context is not part of the documented response.
        if isinstance(data, dict):
            data = {k: v for k, v in data.items() if k != "historical_context"}
        return to_tool_output(data)


class FlashAlphaMaxPainTool(FlashAlphaBaseTool):
    """Max pain analysis. Wraps `FlashAlpha.max_pain`.

    Instantiation:
        ```python
        from langchain_flashalpha import FlashAlphaMaxPainTool

        tool = FlashAlphaMaxPainTool()
        ```

    Invocation:
        ```python
        tool.invoke({"symbol": "SPY"})
        ```
    """

    name: str = "flashalpha_max_pain"
    description: str = (
        "Get max pain for one symbol: the strike where the total value of open "
        "options at expiry is lowest, its distance from the current price, a "
        "bullish, bearish or neutral signal, the put/call open interest ratio, "
        "the pain curve and open interest by strike near the current price, "
        "how max pain lines up with the gamma flip and the call and put walls, "
        "expected move context and a pin probability. Without an expiration it "
        "also lists max pain for each expiry."
    )
    args_schema: type[BaseModel] = FlashAlphaMaxPainInput

    def _run(
        self,
        symbol: str,
        expiration: str | None = None,
        max_strikes: int = 30,
        run_manager: CallbackManagerForToolRun | None = None,
    ) -> str:
        data = call_api(self.client.max_pain, symbol, expiration=expiration)
        return to_tool_output(
            nearest_strikes(data, ("pain_curve", "oi_by_strike"), max_strikes)
        )


_DEFAULT_SCREENER_FIELDS = (
    "symbol",
    "price",
    "regime",
    "net_gex",
    "gamma_flip",
    "call_wall",
    "put_wall",
    "atm_iv",
    "rv_20d",
)


class FlashAlphaScreenerTool(FlashAlphaBaseTool):
    """Live options screener. Wraps `FlashAlpha.screener`.

    Instantiation:
        ```python
        from langchain_flashalpha import FlashAlphaScreenerTool

        tool = FlashAlphaScreenerTool()
        ```

    Invocation:
        ```python
        tool.invoke(
            {
                "conditions": [
                    {"field": "regime", "operator": "eq", "value": "negative_gamma"}
                ],
                "sort_by": "atm_iv",
                "limit": 5,
            }
        )
        ```
    """

    name: str = "flashalpha_screener"
    description: str = (
        "Screen and rank the symbols in the FlashAlpha screener universe by "
        "options analytics. Use it to find symbols that match conditions, for "
        "example names with high implied volatility or names where dealers are "
        "short gamma. Common fields: price, atm_iv, rv_5d, "
        "rv_20d, rv_30d, vrp_20d (implied minus realized vol), vrp_regime, "
        "skew_25d, term_state (contango or backwardation), regime "
        "(positive_gamma, negative_gamma or unknown), net_gex, net_dex, gamma_flip, "
        "call_wall, put_wall, max_pain, pc_ratio_oi, pc_ratio_volume, "
        "zero_dte_pct_of_total, harvest_score, dealer_flow_risk, "
        "days_to_earnings. Returns the matching rows and the match count. For "
        "one symbol in depth use the other FlashAlpha tools."
    )
    args_schema: type[BaseModel] = FlashAlphaScreenerInput

    def _run(
        self,
        conditions: list[FlashAlphaScreenerCondition | dict[str, Any]] | None = None,
        match: Literal["all", "any"] = "all",
        sort_by: str | None = None,
        sort_direction: Literal["asc", "desc"] = "desc",
        fields: list[str] | None = None,
        limit: int = 10,
        run_manager: CallbackManagerForToolRun | None = None,
    ) -> str:
        leaves = [
            c.model_dump(exclude_none=True)
            if isinstance(c, FlashAlphaScreenerCondition)
            else {k: v for k, v in c.items() if v is not None}
            for c in conditions or []
        ]
        filters = (
            {"op": "and" if match == "all" else "or", "conditions": leaves}
            if leaves
            else None
        )
        sort = [{"field": sort_by, "direction": sort_direction}] if sort_by else None
        if fields is None:
            used = [leaf["field"] for leaf in leaves]
            if sort_by:
                used.append(sort_by)
            fields = list(dict.fromkeys([*_DEFAULT_SCREENER_FIELDS, *used]))
        data = call_api(
            self.client.screener,
            filters=filters,
            sort=sort,
            select=fields,
            limit=limit,
        )
        return to_tool_output(data)
