"""LangChain standard tests (`langchain-tests`) for every FlashAlpha tool.

`ToolsUnitTests` checks construction, the env var and the input schema.
`ToolsIntegrationTests` checks that sync and async calls, with and without a
`ToolCall`, return valid `ToolMessage` content. It runs here against a mocked
SDK client, so no network is used. Live calls are in `tests/integration_tests`.
"""

from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool
from langchain_tests.integration_tests import ToolsIntegrationTests
from langchain_tests.unit_tests import ToolsUnitTests

from langchain_flashalpha import (
    FlashAlphaExpectedMoveTool,
    FlashAlphaExposureByStrikeTool,
    FlashAlphaExposureSummaryTool,
    FlashAlphaKeyLevelsTool,
    FlashAlphaMaxPainTool,
    FlashAlphaScreenerTool,
    FlashAlphaVolatilityTool,
    FlashAlphaZeroDteTool,
)
from tests.unit_tests.fakes import make_fake_client


class _UnitBase(ToolsUnitTests):
    tool_class: type[BaseTool]
    example: dict[str, Any]

    @property
    def tool_constructor(self) -> type[BaseTool]:
        return self.tool_class

    @property
    def tool_constructor_params(self) -> dict[str, Any]:
        return {"api_key": "test-api-key"}

    @property
    def tool_invoke_params_example(self) -> dict[str, Any]:
        return self.example

    @property
    def init_from_env_params(self) -> tuple[dict, dict, dict]:
        return (
            {"FLASHALPHA_API_KEY": "env-api-key"},
            {},
            {"api_key": "env-api-key"},
        )


class _ContractBase(ToolsIntegrationTests):
    tool_class: type[BaseTool]
    example: dict[str, Any]

    @property
    def tool_constructor(self) -> BaseTool:
        return self.tool_class(client=make_fake_client())

    @property
    def tool_invoke_params_example(self) -> dict[str, Any]:
        return self.example


EXPOSURE_ARGS = {"symbol": "SPY", "greek": "gex", "max_strikes": 10}
SYMBOL_ARGS = {"symbol": "SPY"}
EXPECTED_MOVE_ARGS = {"symbol": "AAPL", "expiry": "2026-12-18"}
ZERO_DTE_ARGS = {"symbol": "SPX", "strike_range": 0.01}
MAX_PAIN_ARGS = {"symbol": "SPY", "max_strikes": 10}
SCREENER_ARGS = {
    "conditions": [{"field": "regime", "operator": "eq", "value": "negative_gamma"}],
    "sort_by": "atm_iv",
    "limit": 5,
}


class TestExposureByStrikeUnit(_UnitBase):
    tool_class = FlashAlphaExposureByStrikeTool
    example = EXPOSURE_ARGS


class TestKeyLevelsUnit(_UnitBase):
    tool_class = FlashAlphaKeyLevelsTool
    example = SYMBOL_ARGS


class TestExposureSummaryUnit(_UnitBase):
    tool_class = FlashAlphaExposureSummaryTool
    example = SYMBOL_ARGS


class TestExpectedMoveUnit(_UnitBase):
    tool_class = FlashAlphaExpectedMoveTool
    example = EXPECTED_MOVE_ARGS


class TestZeroDteUnit(_UnitBase):
    tool_class = FlashAlphaZeroDteTool
    example = ZERO_DTE_ARGS


class TestVolatilityUnit(_UnitBase):
    tool_class = FlashAlphaVolatilityTool
    example = SYMBOL_ARGS


class TestMaxPainUnit(_UnitBase):
    tool_class = FlashAlphaMaxPainTool
    example = MAX_PAIN_ARGS


class TestScreenerUnit(_UnitBase):
    tool_class = FlashAlphaScreenerTool
    example = SCREENER_ARGS


class TestExposureByStrikeContract(_ContractBase):
    tool_class = FlashAlphaExposureByStrikeTool
    example = EXPOSURE_ARGS


class TestKeyLevelsContract(_ContractBase):
    tool_class = FlashAlphaKeyLevelsTool
    example = SYMBOL_ARGS


class TestExposureSummaryContract(_ContractBase):
    tool_class = FlashAlphaExposureSummaryTool
    example = SYMBOL_ARGS


class TestExpectedMoveContract(_ContractBase):
    tool_class = FlashAlphaExpectedMoveTool
    example = EXPECTED_MOVE_ARGS


class TestZeroDteContract(_ContractBase):
    tool_class = FlashAlphaZeroDteTool
    example = ZERO_DTE_ARGS


class TestVolatilityContract(_ContractBase):
    tool_class = FlashAlphaVolatilityTool
    example = SYMBOL_ARGS


class TestMaxPainContract(_ContractBase):
    tool_class = FlashAlphaMaxPainTool
    example = MAX_PAIN_ARGS


class TestScreenerContract(_ContractBase):
    tool_class = FlashAlphaScreenerTool
    example = SCREENER_ARGS
