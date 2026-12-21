"""Agent loop: policy proposes an action, the toolbox executes it, budgets and the trace wrap every step."""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import guard
from .policy import Policy, RulePolicy
from .tools import Toolbox, ToolError, est_tokens
from .types import Fact, Finish, RunResult


@dataclass
class Budget:
    max_steps: int = 12
    max_tokens: int = 60_000
    max_seconds: float = 60.0


def _h(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:12]


class Agent:
    def __init__(
        self,
        toolbox: Toolbox,
        policy: Policy | None = None,
        budget: Budget | None = None,
        trace_path: Path | None = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.tb, self.policy, self.budget, self.trace_path, self.clock = (
            toolbox,
            policy or RulePolicy(),
            budget or Budget(),
            trace_path,
            clock,
        )

    def run(self, request: str) -> RunResult:
        t0 = self.clock()
        tokens = est_tokens(request)
        steps = calls = errors = 0
        stopped = "done"
        note = ""
        facts: list[Fact] = []
        trace: list[dict[str, Any]] = []
        events: list[dict[str, Any]] = []
        while True:
            if steps >= self.budget.max_steps:
                stopped = "budget_steps"
                break
            if tokens >= self.budget.max_tokens:
                stopped = "budget_tokens"
                break
            if self.clock() - t0 >= self.budget.max_seconds:
                stopped = "budget_seconds"
                break
            act = self.policy.next_action(request)
            if isinstance(act, Finish):
                refusal = getattr(self.policy, "refusal_text", None)
                if refusal and not note:
                    note = f"# No figures reported\n\n{refusal}\n\n_{guard.DISCLAIMER}_"
                    events.append({"event": "declined", "why": act.reason})
                trace.append({"step": steps + 1, "tool": None, "finish": act.reason})
                break
            steps += 1
            calls += 1
            s0 = self.clock()
            obs: dict[str, Any] | None = None
            err: str | None = None
            try:
                obs = self.tb.call(act.tool, act.args)
            except ReplayDivergence:
                raise
            except ToolError as e:
                err = str(e)
                errors += 1
            except Exception as e:  # tool bug: never crash the loop
                err = f"{type(e).__name__}: {e}"[:200]
                errors += 1
            used = est_tokens(act.args) + est_tokens(obs if obs is not None else err)
            tokens += used
            trace.append(
                {
                    "step": steps,
                    "thought": act.thought,
                    "tool": act.tool,
                    "args": act.args,
                    "observation": obs,
                    "error": err,
                    "tokens": used,
                    "ms": round((self.clock() - s0) * 1000, 2),
                    "obs_hash": _h(obs if obs is not None else err),
                }
            )
            self.policy.observe(act, obs, err)
            if act.tool == "write_note" and obs:
                note = obs["note"]
                facts = [Fact(**f) for f in obs["facts"]]
                for d in obs["dropped"]:
                    events.append({"event": "fact_dropped", **d})
                if obs["advice_blocked"]:
                    events.append({"event": "advice_blocked"})
        for f in self.tb.findings:
            events.append({"event": "injection_sanitised", "kind": f.kind, "page": f.page, "excerpt": f.excerpt})
        if stopped != "done" and not note:
            note = f"# Stopped early\n\nThe run stopped because of the {stopped.replace('budget_', '')} budget before a note was written.\n\n_{guard.DISCLAIMER}_"
        elif stopped != "done":
            note += f"\n\n_Run stopped early: {stopped}._"
        seconds = self.clock() - t0
        trace.append(
            {
                "summary": {
                    "request": request,
                    "stopped": stopped,
                    "steps": steps,
                    "tokens": tokens,
                    "note_hash": _h(note),
                }
            }
        )
        if self.trace_path:
            self.trace_path.parent.mkdir(parents=True, exist_ok=True)
            self.trace_path.write_text("\n".join(json.dumps(r, default=str) for r in trace) + "\n", encoding="utf8")
        return RunResult(
            request,
            note,
            facts,
            [],
            steps,
            tokens,
            seconds,
            stopped,
            events,
            str(self.trace_path) if self.trace_path else None,
            calls,
            errors,
            trace,
        )


class ReplayDivergence(AssertionError):
    pass


class ReplayToolbox:
    """Serves recorded observations and checks that the policy asks for exactly the recorded actions."""

    def __init__(self, records: list[dict[str, Any]]):
        self.records = [r for r in records if r.get("tool")]
        self.i = 0
        self.findings: list[guard.Finding] = []

    def call(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        rec = self.records[self.i]
        self.i += 1
        if rec["tool"] != tool or json.loads(json.dumps(args, default=str)) != rec["args"]:
            raise ReplayDivergence(f"replay diverged at step {self.i}: {tool} {args} != {rec['tool']} {rec['args']}")
        if rec["error"]:
            raise ToolError(rec["error"])
        return rec["observation"]  # type: ignore[no-any-return]


def load_trace(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines() if line.strip()]


def replay(path: Path, request: str | None = None) -> RunResult:
    """Re-run the policy against recorded observations: same actions, same note, no document access."""
    rows = load_trace(path)
    summary = rows[-1]["summary"]
    tb = ReplayToolbox(rows[:-1])
    agent = Agent(tb, RulePolicy(), Budget(max_steps=99, max_tokens=10**9, max_seconds=10**6))  # type: ignore[arg-type]
    return agent.run(request or summary["request"])
