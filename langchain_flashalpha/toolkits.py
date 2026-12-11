"""Toolkit that bundles every FlashAlpha tool with one shared client."""

from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool, BaseToolkit
from langchain_core.utils import secret_from_env
from pydantic import ConfigDict, Field, SecretStr, model_validator
from typing_extensions import Self

from langchain_flashalpha._utilities import API_KEY_ENV_VAR, create_client
from langchain_flashalpha.tools import (
    FlashAlphaBaseTool,
    FlashAlphaExpectedMoveTool,
    FlashAlphaExposureByStrikeTool,
    FlashAlphaExposureSummaryTool,
    FlashAlphaKeyLevelsTool,
    FlashAlphaMaxPainTool,
    FlashAlphaScreenerTool,
    FlashAlphaVolatilityTool,
    FlashAlphaZeroDteTool,
)

_TOOL_CLASSES: tuple[type[FlashAlphaBaseTool], ...] = (
    FlashAlphaExposureByStrikeTool,
    FlashAlphaKeyLevelsTool,
    FlashAlphaExposureSummaryTool,
    FlashAlphaExpectedMoveTool,
    FlashAlphaZeroDteTool,
    FlashAlphaVolatilityTool,
    FlashAlphaMaxPainTool,
    FlashAlphaScreenerTool,
)


class FlashAlphaToolkit(BaseToolkit):
    """All FlashAlpha tools, sharing one API client.

    Setup:
        ```bash
        pip install -U "git+https://github.com/FlashAlpha-lab/langchain-flashalpha.git"
        export FLASHALPHA_API_KEY="your-api-key"
        ```

    Instantiation:
        ```python
        from langchain_flashalpha import FlashAlphaToolkit

        toolkit = FlashAlphaToolkit()
        tools = toolkit.get_tools()
        ```
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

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

    @model_validator(mode="after")
    def _init_client(self) -> Self:
        if self.client is None:
            self.client = create_client(
                self.api_key, base_url=self.base_url, timeout=self.timeout
            )
        return self

    def get_tools(self) -> list[BaseTool]:
        """Return one instance of each FlashAlpha tool."""
        shared: dict[str, Any] = {"api_key": self.api_key, "client": self.client}
        return [cls(**shared) for cls in _TOOL_CLASSES]
