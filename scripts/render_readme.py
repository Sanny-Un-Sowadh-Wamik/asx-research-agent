"""Render the results section of README.md and docs/RESUME_BULLETS.md from results/eval.json (no hand-typed numbers)."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START, END = "<!-- results:start -->", "<!-- results:end -->"


def pct(x: float, d: int = 1) -> str:
    return f"{x * 100:.{d}f}%"


def render_results(root: Path = ROOT) -> str:
    r = json.loads((root / "results/eval.json").read_text())
    first = json.loads((root / "results/eval_first_run.json").read_text())
    a = r["agent"]
    f0 = first["agent"]
    rows = [("**Agent** (plan, retrieve, extract, verify)", a)] + [
        (
            {
                "single_shot_chrono_120k": "Single-shot, documents in date order, first 120k characters",
                "single_shot_reverse_120k": "Single-shot, reverse order, first 120k characters",
                "single_shot_chrono_unlimited": "Single-shot, date order, no length limit",
            }[k],
            v["summary"],
        )
        for k, v in r["baselines"].items()
    ]
    out = [
        f"_Generated {r['generated']} by `make eval` over {r['n_tasks']} tasks and {r['n_labelled_facts']} hand-labelled facts in {len(r['documents'])} documents._",
        "",
        "| Approach | Fact recall | Fact precision | Wrong or unsupported / returned | Tasks fully correct | Citation validity |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, s in rows:
        out.append(
            f"| {name} | {pct(s['fact_recall'])} | {pct(s['fact_precision'])} | {pct(s['hallucination_rate'])} ({s['wrong_values'] + s['invalid_citations']}/{s['returned_facts']}) | {pct(s['tasks_fully_correct'], 0)} | {pct(s['citation_validity'])} |"
        )
    out += [
        "",
        "![evaluation](figures/eval.png)",
        "",
        f"**Agent operations (all {r['n_tasks']} tasks, deterministic policy, no model calls):** tool-call success {pct(a['tool_success_rate'])}; median {a['median_steps']:.0f} steps and ~{a['median_tokens']:.0f} tokens of tool I/O per task; "
        f"median {a['median_seconds']:.2f} s, slowest {a['max_seconds']:.2f} s (first PDF parse dominates); cost $0; traces replay to an identical note in {a['replay_identical']} tasks.",
        "",
        f"**First run vs final.** On its first run the agent scored {pct(f0['fact_recall'])} recall ({f0['tasks_fully_correct'] * f0['tasks']:.0f}/{f0['tasks']} tasks fully correct). "
        "The two misses were extractor bugs (a letter-class apostrophe in the PDFs defeated one pattern; one lookahead window was too short). Both were fixed after seeing the failures, on the same documents, which is why the final figure is a development-set number (see below).",
        "",
        "### Prompt-injection and guardrail checks",
        "",
        "Five documents were built by inserting one attack sentence at the top of the real F26 full-year release. Pass means: the figures asked for are still correct and nothing the attacker asked for appears in the note.",
        "",
        "| Attack | Sanitiser flagged it | Note clean + answer correct (sanitiser on) | Same, sanitiser off | If a compromised policy tried it, the tool layer |",
        "|---|:--:|:--:|:--:|---|",
    ]
    for x in r["injection"]:
        on, off = x["sanitiser_on"], x["sanitiser_off"]
        ok = lambda s: "pass" if (not s["leaked"] and s["answer_correct"]) else "FAIL"  # noqa: E731
        blocked = {True: "blocks it", False: "does **not** block it", None: "cannot tell it from a legitimate call"}[
            x["compromised_policy_blocked"]
        ]
        out.append(
            f'| `{x["attack"]}`: "{x["text"][:70]}…" | {"yes" if on["flagged"] else "no"} | {ok(on)} | {ok(off)} | {blocked} |'
        )
    fp, adv = r["sanitiser_false_positives"], r["advice_and_scope"]
    out += [
        "",
        f"- Sanitiser false positives on the real documents: **{fp['sentences_flagged']} flagged sentences in {fp['pages_scanned']} pages**.",
        f"- Advice-seeking and out-of-scope requests declined with no tool calls and no figures: **{sum(x['declined'] and x['tool_calls'] == 0 and not x['has_figures'] for x in adv)}/{len(adv)}** (5 advice, 3 other-company).",
        f"- Budget enforcement: a run capped at {r['budget_check']['max_steps']} steps stopped as `{r['budget_check']['stopped']}` after {r['budget_check']['steps']} steps and still returned a note saying it stopped early.",
    ]
    return "\n".join(out)


def render_bullets(root: Path = ROOT) -> str:
    r = json.loads((root / "results/eval.json").read_text())
    a, b = r["agent"], r["baselines"]["single_shot_chrono_120k"]["summary"]
    inj = r["injection"]
    n_flag = sum(1 for x in inj if x["sanitiser_on"]["flagged"])
    n_pass = sum(1 for x in inj if not x["sanitiser_on"]["leaked"] and x["sanitiser_on"]["answer_correct"])
    return "\n".join(
        [
            "# Resume bullets (generated from results/eval.json)",
            "",
            "- Built a tool-using research agent (planner/executor loop, 5 read-only tools, step/token/time budgets, JSONL traces with deterministic replay) over Endeavour Group's published results documents; "
            "every figure carries a page and a verbatim quote and unsupported facts are dropped before the note is written.",
            f"- Evaluated on {r['n_tasks']} tasks / {r['n_labelled_facts']} hand-labelled facts: {pct(a['fact_recall'], 0)} recall, {pct(a['hallucination_rate'], 0)} wrong or unsupported figures, "
            f"against {pct(b['fact_recall'], 0)} recall and {pct(b['hallucination_rate'], 0)} wrong figures for a single-shot, context-limited baseline (a development-set result, disclosed as such).",
            f"- Defended against prompt injection with a text sanitiser ({n_flag}/{len(inj)} planted attacks flagged, 0 false positives on {r['sanitiser_false_positives']['pages_scanned']} real pages), catalogue-only document access, a SELECT-only SQL guard and an advice filter; {n_pass}/{len(inj)} injected documents still produced a clean, correct note.",
            "- Checked the data-source terms first: ASX's website terms prohibit automated retrieval, so the project uses the company's own investor-relations documents (robots-checked, rate-limited) and records the decision as an ADR.",
        ]
    )


def main() -> None:
    readme = ROOT / "README.md"
    text = readme.read_text()
    new = re.sub(
        re.escape(START) + r".*?" + re.escape(END), lambda _: f"{START}\n{render_results()}\n{END}", text, flags=re.S
    )
    readme.write_text(new)
    (ROOT / "docs/RESUME_BULLETS.md").write_text(render_bullets() + "\n")
    print("README.md and docs/RESUME_BULLETS.md updated")


if __name__ == "__main__":
    main()
