"""Fake SDK client and canned responses for unit tests. No network."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

from flashalpha import FlashAlpha

# Envelope fields the API adds to every response. The tools must drop them.
ENVELOPE: dict[str, Any] = {
    "endpoint_version": "test-version",
    "data_as_of": {"node": "test-node", "equity_feed": "2026-12-07T21:00:00Z"},
}
HIDDEN_KEYS = {"endpoint_version", "data_as_of", "archive_as_of", "node"}

SPOT = 600.0
STRIKES = [float(s) for s in range(580, 621)]  # 41 strikes around spot


def gex_response() -> dict[str, Any]:
    return {
        "symbol": "SPY",
        "underlying_price": SPOT,
        "as_of": "2026-12-07T16:15:00",
        "gamma_flip": 595.0,
        "gamma_flip_status": "available",
        "net_gex": 2.5e9,
        "net_gex_label": "positive",
        "strikes": [
            {
                "strike": s,
                "call_gex": 1.0e6,
                "put_gex": -5.0e5,
                "net_gex": 5.0e5,
                "call_oi": 100,
                "put_oi": 80,
                "call_volume": 10,
                "put_volume": 8,
                "call_oi_change": 1,
                "put_oi_change": -1,
            }
            for s in STRIKES
        ],
        **ENVELOPE,
    }


def greek_response(greek: str) -> dict[str, Any]:
    return {
        "symbol": "QQQ",
        "underlying_price": SPOT,
        "as_of": "2026-12-07T16:15:00",
        f"net_{greek}": 1.0e8,
        "strikes": [
            {
                "strike": s,
                f"call_{greek}": 1.0,
                f"put_{greek}": -1.0,
                f"net_{greek}": 0.0,
            }
            for s in STRIKES
        ],
        **ENVELOPE,
    }


def levels_response() -> dict[str, Any]:
    return {
        "symbol": "SPY",
        "underlying_price": SPOT,
        "as_of": "2026-12-07T16:15:00",
        "levels": {
            "gamma_flip": 595.0,
            "gamma_flip_status": "available",
            "max_positive_gamma": 605.0,
            "max_negative_gamma": 585.0,
            "call_wall": 610.0,
            "put_wall": 590.0,
            "highest_oi_strike": 600.0,
            "zero_dte_magnet": 601.0,
        },
        **ENVELOPE,
    }


def summary_response() -> dict[str, Any]:
    return {
        "symbol": "SPY",
        "underlying_price": SPOT,
        "as_of": "2026-12-07T16:15:00",
        "gamma_flip": 595.0,
        "gamma_flip_status": "available",
        "regime": "positive_gamma",
        "exposures": {
            "net_gex": 2.5e9,
            "net_dex": -4.0e8,
            "net_vex": 1.0e9,
            "net_chex": 8.0e8,
        },
        "interpretation": {
            "gamma": "Dealers long gamma",
            "vanna": "...",
            "charm": "...",
        },
        "hedging_estimate": {
            "spot_down_1pct": {
                "dealer_shares_to_trade": 100,
                "direction": "BUY",
                "notional_usd": 6.0e4,
            },
            "spot_up_1pct": {
                "dealer_shares_to_trade": -100,
                "direction": "SELL",
                "notional_usd": 6.0e4,
            },
        },
        "zero_dte": {
            "net_gex": 2.0e8,
            "pct_of_total_gex": 8.0,
            "expiration": "2026-12-08",
        },
        **ENVELOPE,
    }


def expected_move_response() -> dict[str, Any]:
    # This endpoint has no envelope in the SDK types; archive_as_of is added
    # here to check that it is dropped too.
    return {
        "symbol": "AAPL",
        "underlying_price": 250.0,
        "as_of": "2026-12-07T16:15:00",
        "archive_as_of": "2026-12-07T16:00:00",
        "expected_moves": [
            {
                "expiry": "2026-12-18",
                "daysToExpiry": 11,
                "atmIv": 0.25,
                "expectedMove": 10.9,
                "expectedMovePct": 4.36,
                "lowerBound": 239.1,
                "upperBound": 260.9,
            }
        ],
    }


def zero_dte_response() -> dict[str, Any]:
    return {
        "symbol": "SPX",
        "underlying_price": 6000.0,
        "expiration": "2026-12-08",
        "as_of": "2026-12-08T14:00:00",
        "market_open": True,
        "time_to_close_hours": 2.0,
        "pin_risk": {"pin_score": 55, "max_pain": 6000.0},
        "metadata": {"snapshot_age_seconds": 3, "node": "test-node"},
        "strikes": [{"strike": 6000.0, "net_gex": 1.0}],
        **ENVELOPE,
    }


def volatility_response() -> dict[str, Any]:
    return {
        "symbol": "NVDA",
        "underlying_price": 180.0,
        "as_of": "2026-12-07T16:15:00",
        "realized_vol": {"rv_5d": 40.0, "rv_20d": 45.0},
        "atm_iv": 50.0,
        "term_structure": {"state": "contango"},
        "historical_context": {"status": "partial"},
        **ENVELOPE,
    }


def max_pain_response() -> dict[str, Any]:
    return {
        "symbol": "SPY",
        "underlying_price": SPOT,
        "as_of": "2026-12-07T16:15:00",
        "max_pain_strike": 598.0,
        "signal": "neutral",
        "pain_curve": [
            {"strike": s, "call_pain": 1.0, "put_pain": 1.0, "total_pain": 2.0}
            for s in STRIKES
        ],
        "oi_by_strike": [
            {"strike": s, "call_oi": 1, "put_oi": 1, "total_oi": 2} for s in STRIKES
        ],
        "max_pain_by_expiration": [
            {"expiration": "2026-12-18", "max_pain_strike": 598.0}
        ],
        **ENVELOPE,
    }


def screener_response() -> dict[str, Any]:
    return {
        "meta": {"total_count": 2, "returned_count": 2, "tier": "growth"},
        "data": [
            {"symbol": "TSLA", "price": 400.0, "atm_iv": 60.0},
            {"symbol": "NVDA", "price": 180.0, "atm_iv": 50.0},
        ],
        **ENVELOPE,
    }


def make_fake_client() -> MagicMock:
    """Return a mock `FlashAlpha` client with a canned response per method."""
    client = MagicMock(spec=FlashAlpha)
    client.gex.return_value = gex_response()
    client.dex.return_value = greek_response("dex")
    client.vex.return_value = greek_response("vex")
    client.chex.return_value = greek_response("chex")
    client.exposure_levels.return_value = levels_response()
    client.exposure_summary.return_value = summary_response()
    client.expected_move.return_value = expected_move_response()
    client.zero_dte.return_value = zero_dte_response()
    client.volatility.return_value = volatility_response()
    client.max_pain.return_value = max_pain_response()
    client.screener.return_value = screener_response()
    return client


def find_hidden_keys(value: Any) -> set[str]:
    """Return every hidden key found at any depth."""
    found: set[str] = set()
    if isinstance(value, dict):
        found |= HIDDEN_KEYS & set(value)
        for v in value.values():
            found |= find_hidden_keys(v)
    elif isinstance(value, list):
        for v in value:
            found |= find_hidden_keys(v)
    return found
