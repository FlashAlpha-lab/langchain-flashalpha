"""Unit tests for the FlashAlpha tools. The SDK client is mocked."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock

import pytest
import requests
from flashalpha import NotFoundError, TierRestrictedError
from langchain_core.messages import ToolMessage
from langchain_core.tools import BaseTool, ToolException
from langchain_core.utils.function_calling import convert_to_openai_tool
from pydantic import ValidationError

from langchain_flashalpha import (
    FlashAlphaExpectedMoveTool,
    FlashAlphaExposureByStrikeTool,
    FlashAlphaExposureSummaryTool,
    FlashAlphaKeyLevelsTool,
    FlashAlphaMaxPainTool,
    FlashAlphaScreenerTool,
    FlashAlphaToolkit,
    FlashAlphaVolatilityTool,
    FlashAlphaZeroDteTool,
)
from langchain_flashalpha._utilities import clean_response
from tests.unit_tests.fakes import find_hidden_keys, make_fake_client

TOOL_CLASSES: list[type[BaseTool]] = [
    FlashAlphaExposureByStrikeTool,
    FlashAlphaKeyLevelsTool,
    FlashAlphaExposureSummaryTool,
    FlashAlphaExpectedMoveTool,
    FlashAlphaZeroDteTool,
    FlashAlphaVolatilityTool,
    FlashAlphaMaxPainTool,
    FlashAlphaScreenerTool,
]


@pytest.fixture
def client() -> MagicMock:
    return make_fake_client()


def _invoke(tool: BaseTool, args: dict[str, Any]) -> dict[str, Any]:
    out = tool.invoke(args)
    assert isinstance(out, str)
    data = json.loads(out)
    assert find_hidden_keys(data) == set()
    return data


# --- exposure by strike ------------------------------------------------------


def test_exposure_by_strike_gex_keeps_strikes_closest_to_spot(
    client: MagicMock,
) -> None:
    tool = FlashAlphaExposureByStrikeTool(client=client)
    data = _invoke(tool, {"symbol": " spy ", "max_strikes": 5})

    client.gex.assert_called_once_with("SPY", expiration=None, min_oi=None)
    assert [row["strike"] for row in data["strikes"]] == [
        598.0,
        599.0,
        600.0,
        601.0,
        602.0,
    ]
    assert data["strikes_total"] == 41
    assert data["gamma_flip"] == 595.0


def test_exposure_by_strike_passes_gex_filters(client: MagicMock) -> None:
    tool = FlashAlphaExposureByStrikeTool(client=client)
    _invoke(tool, {"symbol": "SPY", "expiration": "2026-12-18", "min_oi": 500})
    client.gex.assert_called_once_with("SPY", expiration="2026-12-18", min_oi=500)


def test_exposure_by_strike_default_limit(client: MagicMock) -> None:
    data = _invoke(FlashAlphaExposureByStrikeTool(client=client), {"symbol": "SPY"})
    assert len(data["strikes"]) == 30


@pytest.mark.parametrize("greek", ["dex", "vex", "chex"])
def test_exposure_by_strike_routes_other_greeks(client: MagicMock, greek: str) -> None:
    tool = FlashAlphaExposureByStrikeTool(client=client)
    data = _invoke(tool, {"symbol": "qqq", "greek": greek, "expiration": "2026-12-18"})

    getattr(client, greek).assert_called_once_with("QQQ", expiration="2026-12-18")
    client.gex.assert_not_called()
    assert f"net_{greek}" in data


def test_exposure_by_strike_rejects_bad_input(client: MagicMock) -> None:
    tool = FlashAlphaExposureByStrikeTool(client=client)
    with pytest.raises(ValidationError):
        tool.invoke({"symbol": "SPY", "expiration": "12/18/2026"})
    with pytest.raises(ValidationError):
        tool.invoke({"symbol": "SPY", "greek": "theta"})
    with pytest.raises(ValidationError):
        tool.invoke({"symbol": "   "})
    client.gex.assert_not_called()


# --- single-symbol tools -----------------------------------------------------


def test_key_levels(client: MagicMock) -> None:
    data = _invoke(FlashAlphaKeyLevelsTool(client=client), {"symbol": "spy"})
    client.exposure_levels.assert_called_once_with("SPY")
    assert data["levels"]["call_wall"] == 610.0
    assert data["levels"]["put_wall"] == 590.0


def test_exposure_summary(client: MagicMock) -> None:
    data = _invoke(FlashAlphaExposureSummaryTool(client=client), {"symbol": "SPY"})
    client.exposure_summary.assert_called_once_with("SPY")
    assert data["regime"] == "positive_gamma"


def test_expected_move(client: MagicMock) -> None:
    tool = FlashAlphaExpectedMoveTool(client=client)
    data = _invoke(tool, {"symbol": "aapl", "expiry": "2026-12-18"})
    client.expected_move.assert_called_once_with("AAPL", expiry="2026-12-18")
    assert data["expected_moves"][0]["expectedMove"] == 10.9


def test_zero_dte(client: MagicMock) -> None:
    tool = FlashAlphaZeroDteTool(client=client)
    data = _invoke(tool, {"symbol": "spx", "strike_range": 0.01})
    client.zero_dte.assert_called_once_with("SPX", strike_range=0.01, expiry=None)
    assert data["pin_risk"]["pin_score"] == 55
    assert "node" not in data["metadata"]


def test_zero_dte_defaults_to_strikes_within_one_percent(client: MagicMock) -> None:
    _invoke(
        FlashAlphaZeroDteTool(client=client), {"symbol": "SPY", "expiry": "2026-12-09"}
    )
    client.zero_dte.assert_called_once_with(
        "SPY", strike_range=0.01, expiry="2026-12-09"
    )


def test_zero_dte_rejects_out_of_range_strike_range(client: MagicMock) -> None:
    with pytest.raises(ValidationError):
        FlashAlphaZeroDteTool(client=client).invoke(
            {"symbol": "SPX", "strike_range": 0.5}
        )


def test_volatility(client: MagicMock) -> None:
    data = _invoke(FlashAlphaVolatilityTool(client=client), {"symbol": "NVDA"})
    client.volatility.assert_called_once_with("NVDA")
    assert data["term_structure"]["state"] == "contango"
    assert "historical_context" not in data


def test_max_pain_trims_both_strike_tables(client: MagicMock) -> None:
    tool = FlashAlphaMaxPainTool(client=client)
    data = _invoke(
        tool, {"symbol": "SPY", "expiration": "2026-12-18", "max_strikes": 3}
    )
    client.max_pain.assert_called_once_with("SPY", expiration="2026-12-18")
    assert [r["strike"] for r in data["pain_curve"]] == [599.0, 600.0, 601.0]
    assert [r["strike"] for r in data["oi_by_strike"]] == [599.0, 600.0, 601.0]
    assert data["pain_curve_total"] == 41
    assert data["max_pain_strike"] == 598.0


# --- screener ----------------------------------------------------------------


def test_screener_builds_and_filter_and_default_fields(client: MagicMock) -> None:
    tool = FlashAlphaScreenerTool(client=client)
    data = _invoke(
        tool,
        {
            "conditions": [
                {"field": "regime", "operator": "eq", "value": "negative_gamma"},
                {"field": "vrp_20d", "operator": "gte", "value": 2},
                {"field": "next_earnings_date", "operator": "is_null"},
            ],
            "sort_by": "atm_iv",
            "limit": 5,
        },
    )
    kwargs = client.screener.call_args.kwargs
    assert kwargs["filters"] == {
        "op": "and",
        "conditions": [
            {"field": "regime", "operator": "eq", "value": "negative_gamma"},
            {"field": "vrp_20d", "operator": "gte", "value": 2.0},
            {"field": "next_earnings_date", "operator": "is_null"},
        ],
    }
    assert kwargs["sort"] == [{"field": "atm_iv", "direction": "desc"}]
    assert kwargs["limit"] == 5
    assert kwargs["select"][0] == "symbol"
    assert {"vrp_20d", "next_earnings_date", "atm_iv"} <= set(kwargs["select"])
    assert len(kwargs["select"]) == len(set(kwargs["select"]))
    assert data["meta"]["total_count"] == 2


def test_screener_any_match_explicit_fields_and_no_filter(client: MagicMock) -> None:
    tool = FlashAlphaScreenerTool(client=client)
    _invoke(
        tool,
        {
            "conditions": [
                {"field": "term_state", "operator": "in", "value": ["backwardation"]},
                {"field": "atm_iv", "operator": "between", "value": [30, 60]},
            ],
            "match": "any",
            "fields": ["symbol", "atm_iv"],
            "sort_by": "atm_iv",
            "sort_direction": "asc",
        },
    )
    kwargs = client.screener.call_args.kwargs
    assert kwargs["filters"]["op"] == "or"
    assert kwargs["select"] == ["symbol", "atm_iv"]
    assert kwargs["sort"] == [{"field": "atm_iv", "direction": "asc"}]
    assert kwargs["limit"] == 10

    client.screener.reset_mock()
    _invoke(tool, {})
    kwargs = client.screener.call_args.kwargs
    assert kwargs["filters"] is None
    assert kwargs["sort"] is None


# --- errors ------------------------------------------------------------------


def test_plan_restriction_is_returned_to_the_model(client: MagicMock) -> None:
    client.exposure_summary.side_effect = TierRestrictedError(
        "Exposure summary requires the Growth plan.",
        status_code=403,
        current_plan="free",
        required_plan="growth",
    )
    out = FlashAlphaExposureSummaryTool(client=client).invoke({"symbol": "SPY"})
    assert "403" in out
    assert "Required plan: growth" in out
    assert "Current plan: free" in out


def test_errors_raise_when_handle_tool_error_is_off(client: MagicMock) -> None:
    client.exposure_levels.side_effect = NotFoundError(
        "Symbol not found", status_code=404
    )
    tool = FlashAlphaKeyLevelsTool(client=client, handle_tool_error=False)
    with pytest.raises(ToolException, match="404"):
        tool.invoke({"symbol": "NOPE"})


def test_network_errors_become_tool_errors(client: MagicMock) -> None:
    client.volatility.side_effect = requests.ConnectionError("connection refused")
    out = FlashAlphaVolatilityTool(client=client).invoke({"symbol": "SPY"})
    assert out.startswith("Could not reach the FlashAlpha API")


# --- API key and client ------------------------------------------------------


def test_missing_api_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FLASHALPHA_API_KEY", raising=False)
    with pytest.raises(ValueError, match="FLASHALPHA_API_KEY"):
        FlashAlphaKeyLevelsTool()
    with pytest.raises(ValueError, match="FLASHALPHA_API_KEY"):
        FlashAlphaToolkit()


def test_api_key_from_env_is_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FLASHALPHA_API_KEY", "env-secret-key")
    tool = FlashAlphaKeyLevelsTool()
    assert tool.api_key is not None
    assert tool.api_key.get_secret_value() == "env-secret-key"
    assert tool.client.api_key == "env-secret-key"
    assert "env-secret-key" not in repr(tool)
    assert "env-secret-key" not in str(tool.model_dump())


def test_constructor_api_key_wins_over_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FLASHALPHA_API_KEY", "env-key")
    tool = FlashAlphaKeyLevelsTool(api_key="arg-key", timeout=5)
    assert tool.client.api_key == "arg-key"
    assert tool.client.timeout == 5


# --- toolkit -----------------------------------------------------------------


def test_toolkit_returns_every_tool_with_one_shared_client() -> None:
    toolkit = FlashAlphaToolkit(api_key="test-key")
    tools = toolkit.get_tools()
    assert [type(t) for t in tools] == TOOL_CLASSES
    assert len({t.name for t in tools}) == len(tools)
    assert all(t.client is toolkit.client for t in tools)


def test_toolkit_accepts_a_client(client: MagicMock) -> None:
    tools = FlashAlphaToolkit(client=client).get_tools()
    levels = next(t for t in tools if t.name == "flashalpha_key_levels")
    _invoke(levels, {"symbol": "SPY"})
    client.exposure_levels.assert_called_once_with("SPY")


# --- LangChain integration ---------------------------------------------------


async def test_async_invoke(client: MagicMock) -> None:
    out = await FlashAlphaKeyLevelsTool(client=client).ainvoke({"symbol": "SPY"})
    assert json.loads(out)["symbol"] == "SPY"


def test_tool_call_returns_tool_message(client: MagicMock) -> None:
    tool = FlashAlphaExpectedMoveTool(client=client)
    msg = tool.invoke(
        {"args": {"symbol": "AAPL"}, "id": "1", "name": tool.name, "type": "tool_call"}
    )
    assert isinstance(msg, ToolMessage)
    assert msg.tool_call_id == "1"
    assert json.loads(msg.content)["symbol"] == "AAPL"


@pytest.mark.parametrize("tool_class", TOOL_CLASSES)
def test_schema_converts_for_tool_calling(
    tool_class: type[BaseTool], client: MagicMock
) -> None:
    tool = tool_class(client=client)
    spec = convert_to_openai_tool(tool)
    assert spec["function"]["name"] == tool.name
    assert spec["function"]["description"] == tool.description
    assert "client" not in spec["function"]["parameters"]["properties"]
    assert "api_key" not in spec["function"]["parameters"]["properties"]


@pytest.mark.parametrize("tool_class", TOOL_CLASSES)
def test_descriptions_follow_text_rules(
    tool_class: type[BaseTool], client: MagicMock
) -> None:
    description = tool_class(client=client).description
    assert "—" not in description
    assert "!" not in description
    assert tool_class(client=client).name.startswith("flashalpha_")


def test_clean_response_removes_hidden_keys_at_any_depth() -> None:
    data = {
        "a": 1,
        "endpoint_version": "x",
        "rows": [{"b": 2, "node": "n", "inner": {"archive_as_of": "t", "c": 3}}],
        "data_as_of": {"node": "n"},
    }
    assert clean_response(data) == {"a": 1, "rows": [{"b": 2, "inner": {"c": 3}}]}
