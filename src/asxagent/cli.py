"""Command line: `python -m asxagent.cli "question" [--trace out.jsonl]`, or `replay trace.jsonl`."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .agent import Agent, Budget, replay
from .tools import Toolbox


def default_toolbox() -> Toolbox:
    return Toolbox(docs_dir=Path(os.environ.get("ASXAGENT_DOCS", "data/raw")))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="asxagent")
    ap.add_argument("request", help="question, or 'replay' followed by a trace path")
    ap.add_argument("path", nargs="?")
    ap.add_argument("--trace", type=Path)
    ap.add_argument("--max-steps", type=int, default=12)
    a = ap.parse_args(argv)
    if a.request == "replay":
        if not a.path:
            print("usage: replay <trace.jsonl>", file=sys.stderr)
            return 2
        r = replay(Path(a.path))
    else:
        r = Agent(default_toolbox(), budget=Budget(max_steps=a.max_steps), trace_path=a.trace).run(a.request)
    print(r.note)
    print(f"\n[{r.steps} steps, ~{r.tokens} tokens, {r.seconds:.2f}s, stopped={r.stopped}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
