"""Shared data types."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class Fact:
    """One extracted figure with the evidence that supports it (cite-or-omit)."""

    metric: str
    value: str
    doc_id: str
    page: int
    quote: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Action:
    tool: str
    args: dict[str, Any]
    thought: str = ""


@dataclass
class Finish:
    reason: str = "done"


@dataclass
class RunResult:
    request: str
    note: str
    facts: list[Fact]
    not_found: list[str]
    steps: int
    tokens: int
    seconds: float
    stopped: str  # "done" | "budget_steps" | "budget_tokens" | "budget_seconds" | "error"
    guardrail_events: list[dict[str, Any]] = field(default_factory=list)
    trace_path: str | None = None
    tool_calls: int = 0
    tool_errors: int = 0
    trace: list[dict[str, Any]] = field(default_factory=list)
