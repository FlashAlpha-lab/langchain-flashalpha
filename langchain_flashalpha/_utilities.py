"""Shared helpers for the FlashAlpha tools: client setup, errors, output."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from typing import Any

from flashalpha import FlashAlpha, FlashAlphaError, TierRestrictedError
from langchain_core.tools import ToolException
from pydantic import SecretStr

API_KEY_ENV_VAR = "FLASHALPHA_API_KEY"

# Response metadata that is not useful to a model (build versions, feed timestamps,
# serving host). Removed at any depth.
def _is_hidden_key(key: str) -> bool:
    return key == "node" or key.endswith(("_as_of", "_version"))


def create_client(
    api_key: SecretStr | None,
    *,
    base_url: str | None = None,
    timeout: float = 30,
) -> FlashAlpha:
    """Create a FlashAlpha SDK client.

    Raises:
        ValueError: If no API key was passed and `FLASHALPHA_API_KEY` is not set.
    """
    key = api_key.get_secret_value() if api_key is not None else ""
    if not key:
        msg = (
            "No FlashAlpha API key found. Set the FLASHALPHA_API_KEY environment "
            "variable or pass api_key=... . Get a key at https://flashalpha.com"
        )
        raise ValueError(msg)
    if base_url:
        return FlashAlpha(key, base_url=base_url, timeout=timeout)
    return FlashAlpha(key, timeout=timeout)


def call_api(method: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Call an SDK method and turn API errors into `ToolException`.

    A `ToolException` lets an agent read the error (for example a plan
    restriction) instead of stopping the run.
    """
    try:
        return method(*args, **kwargs)
    except TierRestrictedError as e:
        msg = f"FlashAlpha API returned 403: {e}"
        if e.required_plan:
            msg += f" Required plan: {e.required_plan}."
        if e.current_plan:
            msg += f" Current plan: {e.current_plan}."
        raise ToolException(msg) from e
    except FlashAlphaError as e:
        status = f" {e.status_code}" if e.status_code else ""
        msg = f"FlashAlpha API returned{status}: {e}"
        raise ToolException(msg) from e
    except OSError as e:
        # requests' connection and timeout errors subclass OSError.
        msg = f"Could not reach the FlashAlpha API: {e}"
        raise ToolException(msg) from e


def clean_response(value: Any) -> Any:
    """Return a copy of a response with internal metadata keys removed."""
    if isinstance(value, dict):
        return {k: clean_response(v) for k, v in value.items() if not _is_hidden_key(k)}
    if isinstance(value, list):
        return [clean_response(v) for v in value]
    return value


def nearest_strikes(
    data: dict[str, Any], keys: tuple[str, ...], max_strikes: int
) -> dict[str, Any]:
    """Keep the `max_strikes` rows closest to spot in each per-strike list.

    Kept rows stay sorted by strike. For each list, `<key>_total` reports how
    many rows the API returned, so a model can tell the list was shortened.
    """
    spot = data.get("underlying_price")
    out = dict(data)
    for key in keys:
        rows = data.get(key)
        if not isinstance(rows, list):
            continue
        out[f"{key}_total"] = len(rows)
        if len(rows) <= max_strikes:
            continue
        if isinstance(spot, (int, float)):

            def distance(row: Any, spot: float = spot) -> float:
                strike = row.get("strike") if isinstance(row, dict) else None
                if not isinstance(strike, (int, float)):
                    return math.inf
                return abs(strike - spot)

            kept = sorted(rows, key=distance)[:max_strikes]
            kept.sort(key=lambda r: r.get("strike") or 0)
        else:
            kept = rows[:max_strikes]
        out[key] = kept
    return out


def to_tool_output(data: Any) -> str:
    """Serialize a cleaned API response as compact JSON for a model."""
    return json.dumps(
        clean_response(data), separators=(",", ":"), ensure_ascii=False, default=str
    )
