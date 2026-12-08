"""Live smoke tests against the FlashAlpha API.

Skipped unless `FLASHALPHA_API_KEY` is set. Each test makes one API call, eight
in total. A tool whose endpoint is not included in the key's plan is skipped,
not failed. Run with `-s` to print each tool's output.
"""

from __future__ import annotations

import json
import os
from typing import Any

import pytest
from langchain_core.tools import BaseTool, ToolException

from langchain_flashalpha import FlashAlphaToolkit

pytestmark = pytest.mark.skipif(
    not os.environ.get("FLASHALPHA_API_KEY"),
    reason="FLASHALPHA_API_KEY is not set",
)

HIDDEN_KEYS = {"endpoint_version", "data_as_of", "archive_as_of", "node"}


def _hidden_keys(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        found |= HIDDEN_KEYS & set(value)
        for v in value.values():
            found |= _hidden_keys(v)
    elif isinstance(value, list):
        for v in value:
            found |= _hidden_keys(v)
    return found


@pytest.fixture(scope="module")
def tools() -> dict[str, BaseTool]:
    result = {}
    for tool in FlashAlphaToolkit().get_tools():
        tool.handle_tool_error = False  # surface errors to the test
        result[tool.name] = tool
    return result


def _call(tool: BaseTool, args: dict[str, Any]) -> dict[str, Any]:
    try:
        out = tool.invoke(args)
    except ToolException as e:
        if " 403" in str(e):
            pytest.skip(f"{tool.name}: endpoint not included in this plan")
        raise
    assert isinstance(out, str)
    print(f"\n--- {tool.name} ({len(out)} chars)\n{out}")
    data = json.loads(out)
    assert _hidden_keys(data) == set()
    return data


def test_exposure_by_strike(tools: dict[str, BaseTool]) -> None:
    data = _call(
        tools["flashalpha_exposure_by_strike"],
        {"symbol": "SPY", "greek": "gex", "max_strikes": 10},
    )
    assert data["symbol"] == "SPY"
    assert "net_gex" in data
    assert 0 < len(data["strikes"]) <= 10


def test_key_levels(tools: dict[str, BaseTool]) -> None:
    data = _call(tools["flashalpha_key_levels"], {"symbol": "SPY"})
    assert "call_wall" in data["levels"]
    assert "put_wall" in data["levels"]


def test_exposure_summary(tools: dict[str, BaseTool]) -> None:
    data = _call(tools["flashalpha_exposure_summary"], {"symbol": "QQQ"})
    assert "exposures" in data
    assert "regime" in data


def test_expected_move(tools: dict[str, BaseTool]) -> None:
    data = _call(tools["flashalpha_expected_move"], {"symbol": "AAPL"})
    assert len(data["expected_moves"]) > 0


def test_zero_dte(tools: dict[str, BaseTool]) -> None:
    data = _call(tools["flashalpha_zero_dte"], {"symbol": "SPY", "strike_range": 0.01})
    assert data["symbol"] == "SPY"
    assert data.get("no_zero_dte") or "pin_risk" in data


def test_volatility(tools: dict[str, BaseTool]) -> None:
    data = _call(tools["flashalpha_volatility"], {"symbol": "SPY"})
    assert "realized_vol" in data
    assert "term_structure" in data


def test_max_pain(tools: dict[str, BaseTool]) -> None:
    data = _call(tools["flashalpha_max_pain"], {"symbol": "SPY", "max_strikes": 10})
    assert "max_pain_strike" in data
    assert len(data["pain_curve"]) <= 10


def test_screener(tools: dict[str, BaseTool]) -> None:
    data = _call(
        tools["flashalpha_screener"],
        {
            "conditions": [{"field": "atm_iv", "operator": "gt", "value": 0}],
            "sort_by": "atm_iv",
            "limit": 5,
        },
    )
    assert "total_count" in data["meta"]
    assert 0 < len(data["data"]) <= 5
    assert "symbol" in data["data"][0]
