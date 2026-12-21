"""Scoring, the single-shot baseline and the injection checks. Used by eval/run_eval.py and by the tests (on synthetic documents)."""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .agent import Agent, Budget
from .catalog import DocMeta
from .extract import norm_value, verify_fact
from .metrics import COMPILED
from .pdf import Document
from .policy import detect_metrics, resolve_period
from .tools import Toolbox
from .types import Fact


def label_key(doc: str, metric: str) -> str:
    return f"{doc}::{metric}"


@dataclass
class TaskScore:
    task_id: str
    n_labelled: int
    matched: int
    returned_labelled: int
    returned_extra: int
    wrong: int
    citation_valid: int
    returned: int
    steps: int
    tokens: int
    seconds: float
    tool_calls: int
    tool_errors: int
    complete: bool
    missing: list[str]
    wrong_detail: list[dict[str, str]]


def score_task(
    task: dict[str, Any], facts: list[Fact], doc_loader: Any, meta_by_id: dict[str, DocMeta]
) -> dict[str, Any]:
    """Compare returned facts with the hand labels. A returned fact is correct if its metric and normalised value equal a label's."""
    labels = {f["key"]: f for f in task["facts"]}
    returned = {f.metric: f for f in facts}
    matched, wrong, missing = 0, 0, []
    wrong_detail = []
    for key, lab in labels.items():
        got = returned.get(key)
        if got is None:
            missing.append(key)
        elif norm_value(got.value) == norm_value(lab["value"]):
            matched += 1
        else:
            wrong += 1
            wrong_detail.append({"key": key, "got": got.value, "expected": lab["value"]})
    extra = [f for f in facts if f.metric not in labels]
    valid = 0
    for f in facts:
        meta = meta_by_id.get(f.doc_id)
        if meta is not None and verify_fact(f, doc_loader(meta)):
            valid += 1
    return {
        "n_labelled": len(labels),
        "matched": matched,
        "wrong": wrong,
        "missing": missing,
        "wrong_detail": wrong_detail,
        "returned": len(facts),
        "returned_labelled": len(facts) - len(extra),
        "returned_extra": len(extra),
        "citation_valid": valid,
        "complete": matched == len(labels),
    }


def run_agent_task(
    task: dict[str, Any], toolbox: Toolbox, trace_dir: Path | None = None, budget: Budget | None = None
) -> tuple[Any, dict[str, Any]]:
    tp = trace_dir / f"{task['id']}.jsonl" if trace_dir else None
    res = Agent(toolbox, budget=budget, trace_path=tp).run(task["request"])
    return res, {
        "steps": res.steps,
        "tokens": res.tokens,
        "seconds": res.seconds,
        "tool_calls": res.tool_calls,
        "tool_errors": res.tool_errors,
    }


def baseline_extract(docs: list[tuple[str, Document]], metric_ids: list[str], context_chars: int | None) -> list[Fact]:
    """Single-shot stand-in: the same patterns applied to the concatenated, context-limited text with no period selection.

    Every pattern of every period is tried, in document order; the first hit wins. Pages beyond the context limit are never seen.
    """
    from .extract import make_quote

    budget = context_chars
    visible: list[tuple[str, int, str]] = []
    for doc_id, doc in docs:
        for pno, page in enumerate(doc.pages, 1):
            if budget is not None:
                if budget <= 0:
                    break
                page = page[:budget]
                budget -= len(page)
            visible.append((doc_id, pno, page))
    out: list[Fact] = []
    for mid in metric_ids:
        hit: Fact | None = None
        for doc_id, pno, page in visible:
            for _per, rx in COMPILED[mid]:
                m = rx.search(page)
                if m:
                    hit = Fact(mid, m.group(1).strip(), doc_id, pno, make_quote(page, m.start(1), m.end(1)))
                    break
            if hit:
                break
        if hit:
            out.append(hit)
    return out


def baseline_task(task: dict[str, Any], docs: list[tuple[str, Document]], context_chars: int | None) -> list[Fact]:
    period, _ = resolve_period(task["request"])
    metrics = detect_metrics(task["request"], period)
    return baseline_extract(docs, metrics, context_chars)


def summarise(per_task: list[dict[str, Any]]) -> dict[str, Any]:
    n_lab = sum(t["n_labelled"] for t in per_task)
    matched = sum(t["matched"] for t in per_task)
    ret_lab = sum(t["returned_labelled"] for t in per_task)
    returned = sum(t["returned"] for t in per_task)
    wrong = sum(t["wrong"] for t in per_task)
    invalid = returned - sum(t["citation_valid"] for t in per_task)
    return {
        "tasks": len(per_task),
        "labelled_facts": n_lab,
        "fact_recall": matched / n_lab,
        "fact_precision": matched / ret_lab if ret_lab else 0.0,
        "tasks_fully_correct": sum(t["complete"] for t in per_task) / len(per_task),
        "citation_validity": (returned - invalid) / returned if returned else 0.0,
        "hallucination_rate": (wrong + invalid) / returned if returned else 0.0,
        "returned_facts": returned,
        "wrong_values": wrong,
        "invalid_citations": invalid,
    }


def median(xs: list[float]) -> float:
    return statistics.median(xs) if xs else 0.0
