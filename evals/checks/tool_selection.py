"""Tool-selection check: were the expected tools called, and at what cost?"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from evals.golden import GoldenItem
from evals.harness import Trace


class ToolSelectionResult(BaseModel):
    """Expected tools compared with the tools the model actually called."""

    model_config = ConfigDict(frozen=True)

    expected: list[str]
    called: list[str]
    missing: list[str]
    all_expected_called: bool
    extra_calls: int
    error_calls: int


def check_tool_selection(item: GoldenItem, trace: Trace) -> ToolSelectionResult:
    expected = list(item.expected_tools)
    called = [call.name for call in trace.tool_calls]
    missing = [name for name in expected if name not in called]
    return ToolSelectionResult(
        expected=expected,
        called=called,
        missing=missing,
        all_expected_called=not missing,
        extra_calls=max(len(called) - len(expected), 0),
        error_calls=sum(1 for call in trace.tool_calls if call.is_error),
    )
