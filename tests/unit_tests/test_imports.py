"""Check the public API of `langchain_flashalpha`."""

from langchain_flashalpha import __all__

EXPECTED_ALL = [
    "FlashAlphaBaseTool",
    "FlashAlphaExpectedMoveTool",
    "FlashAlphaExposureByStrikeTool",
    "FlashAlphaExposureSummaryTool",
    "FlashAlphaKeyLevelsTool",
    "FlashAlphaMaxPainTool",
    "FlashAlphaScreenerTool",
    "FlashAlphaToolkit",
    "FlashAlphaVolatilityTool",
    "FlashAlphaZeroDteTool",
    "__version__",
]


def test_all_imports() -> None:
    assert sorted(EXPECTED_ALL) == sorted(__all__)
