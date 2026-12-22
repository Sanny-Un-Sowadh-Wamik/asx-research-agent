"""Blind test on documents the extraction rules were not written against (F25 releases, a year before the development set).

The labels below were typed from the PDFs *before* the agent was run on them. Extraction patterns are unchanged. The only
adaptation is routing: the agent knows F26 periods only, so each F25 file is placed in the matching F26 slot
(full year, half year, first quarter). Run `python eval/unseen.py` with the four PDFs in data/unseen/.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from asxagent import policy  # noqa: E402
from asxagent.agent import Agent  # noqa: E402
from asxagent.catalog import DocMeta  # noqa: E402
from asxagent.extract import verify_fact  # noqa: E402
from asxagent.pdf import load_pdf  # noqa: E402
from asxagent.tools import Toolbox  # noqa: E402

DOCS_DIR = Path("data/unseen")
FILES = {  # slot the agent understands -> the F25 file placed in it, and its page on the investor site
    "FY26": "EDV_F25_Profit_Announcement.pdf",
    "H1F26": "EDV_H1_F25_Profit_Announcement.pdf",
    "Q1F26": "EDV_Q1_F25_Trading_Update.pdf",
}
FY, H1, Q1 = "FY26", "H1F26", "Q1F26"
# (id, request, [(slot, page, metric, value, quote)])
TASKS = [
    (
        "U01",
        "What were Endeavour Group's group sales for the F25 full year, and how did they change?",
        [
            (FY, 1, "group_sales", "$12.1 billion", "full year sales of $12.1 billion, down 0.3%"),
            (FY, 1, "group_sales_growth", "0.3%", "full year sales of $12.1 billion, down 0.3%"),
        ],
    ),
    (
        "U02",
        "What was Endeavour Group's EBIT for the F25 full year, and how did it change?",
        [
            (FY, 2, "underlying_ebit", "$926 million", "Group EBIT of $926 million fell by 11.0%"),
            (FY, 2, "underlying_ebit_change", "11.0%", "Group EBIT of $926 million fell by 11.0%"),
        ],
    ),
    (
        "U03",
        "What was Endeavour Group's NPAT for F25?",
        [(FY, 5, "underlying_npat", "$426 million", "Profit for the year after income tax was $426 million")],
    ),
    (
        "U04",
        "What final dividend did Endeavour Group declare for F25 and what was the payout ratio?",
        [
            (FY, 5, "final_dividend", "6.3 cents", "final dividend of 6.3 cents per ordinary share"),
            (FY, 5, "payout_ratio", "79%", "payout ratio of 79%"),
        ],
    ),
    (
        "U05",
        "What was Endeavour Group's cash realisation in F25?",
        [(FY, 4, "cash_realisation", "110%", "cash realisation of 110%")],
    ),
    (
        "U06",
        "What were Endeavour Group's Retail sales in F25?",
        [(FY, 1, "retail_sales", "$10.0 billion", "Retail sales of $10.0 billion fell by 1.2%")],
    ),
    (
        "U07",
        "What were Endeavour Group's Hotels sales in F25?",
        [(FY, 1, "hotel_sales", "$2.1 billion", "to $2.1 billion")],
    ),
    (
        "U08",
        "What capex guidance did Endeavour Group give for F26 in its F25 full-year result?",
        [(FY, 3, "capex_guidance", "$420 million and $470 million", "between $420 million and $470 million")],
    ),
    (
        "U09",
        "What was Endeavour Group's leverage ratio at the end of F25?",
        [(FY, 5, "leverage_ratio", "3.6x", "leverage ratio of 3.6x")],
    ),
    (
        "U10",
        "What were Endeavour Group's group sales and underlying EBIT in the F25 half year (H1)?",
        [
            (H1, 1, "group_sales", "$6.6 billion", "first half sales of $6.6 billion"),
            (H1, 4, "underlying_ebit", "$595 million", "EBIT of $595 million"),
        ],
    ),
    (
        "U11",
        "What were NPAT and the interim dividend for Endeavour Group in the F25 half year (H1)?",
        [
            (H1, 4, "underlying_npat", "$298 million", "after income tax was $298 million"),
            (H1, 4, "interim_dividend", "12.5 cents", "interim dividend of 12.5 cents per ordinary share"),
        ],
    ),
    (
        "U12",
        "What were Endeavour Group's Retail sales in the F25 half year (H1)?",
        [(H1, 1, "retail_sales", "$5.5 billion", "to $5.5 billion")],
    ),
    (
        "U13",
        "What were Endeavour Group's Hotels sales in the F25 half year (H1)?",
        [(H1, 1, "hotel_sales", "$1.1 billion", "Hotel sales grew by 3.3% to $1.1 billion")],
    ),
    (
        "U14",
        "What did the first-quarter F25 update report for Group sales, Dan Murphy's and BWS sales and Hotels sales?",
        [
            (Q1, 1, "group_sales", "3,105", "Group 3,105 3,091"),
            (Q1, 2, "dm_bws_sales", "$2,466 million", "BWS sales of $2,466 million"),
            (Q1, 3, "hotels_sales", "$567 million", "Hotels sales of $567 million"),
        ],
    ),
    (
        "U15",
        "What did Endeavour Group say about pub+ members and team size in its Q1 F25 update?",
        [
            (Q1, 3, "pub_plus_members", "211,000", "with 211,000 registered users"),
            (Q1, 2, "team_members", "30,000", "30,000 team members"),
        ],
    ),
]


def norm(v: str) -> str:
    """Whitespace- and case-insensitive; 'billion'/'million' equal 'b'/'m'; a bare figure equals the same figure with '$m'."""
    s = re.sub(r"\s+", "", v).lower().replace("billion", "b").replace("million", "m")
    return re.sub(r"^\$?([\d,]+)m?$", r"\1", s)


def squash(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("’", "'").replace("ʼ", "'"))


def main() -> int:
    cat = [
        DocMeta(doc_id=f"unseen-{slot.lower()}", ticker="EDV", company="Endeavour Group Limited", period=slot,
                kind="trading_update" if slot == Q1 else "results_release", title=f, file=f, period_end=None,
                source_url="see DATA_SOURCES.md", sha256="")
        for slot, f in FILES.items()
    ]  # fmt: skip
    docs = {m.period: load_pdf(DOCS_DIR / m.file) for m in cat}
    bad = [
        (t, m, q)
        for t, _, facts in TASKS
        for slot, page, m, _, q in facts
        if squash(q) not in squash(docs[slot].page(page))
    ]
    if bad:
        print("label quotes not found on their page:", bad)
        return 1

    original = policy.resolve_period
    policy.resolve_period = lambda r: original(re.sub(r"(?i)\bf25\b", "F26", r))  # routing only
    policy.outside_catalogue = lambda r: False  # these F25 files are placed in the catalogue on purpose
    per_task = []
    for tid, request, facts in TASKS:
        res = Agent(Toolbox(docs_dir=DOCS_DIR, catalog=cat)).run(request)
        got = {f.metric: f for f in res.facts}
        labels = {m: v for _, _, m, v, _ in facts}
        matched = [m for m, v in labels.items() if m in got and norm(got[m].value) == norm(v)]
        wrong = [
            {"metric": m, "got": got[m].value, "expected": v}
            for m, v in labels.items()
            if m in got and m not in matched
        ]
        valid = sum(1 for f in res.facts for m in cat if m.doc_id == f.doc_id and verify_fact(f, docs[m.period]))
        per_task.append({
            "id": tid, "request": request, "labelled": len(labels), "matched": len(matched), "wrong": wrong,
            "missing": [m for m in labels if m not in got], "returned": len(res.facts), "citation_valid": valid,
            "unlabelled": [{"metric": f.metric, "value": f.value} for f in res.facts if f.metric not in labels],
        })  # fmt: skip
    n = sum(t["labelled"] for t in per_task)
    summary = {
        "tasks": len(per_task),
        "labelled_facts": n,
        "matched": sum(t["matched"] for t in per_task),
        "wrong": sum(len(t["wrong"]) for t in per_task),
        "missing": sum(len(t["missing"]) for t in per_task),
        "returned": sum(t["returned"] for t in per_task),
        "citation_valid": sum(t["citation_valid"] for t in per_task),
    }
    summary["recall"] = summary["matched"] / n
    Path("results/eval_unseen.json").write_text(json.dumps({"summary": summary, "per_task": per_task}, indent=1) + "\n")
    print(json.dumps(summary))
    for t in per_task:
        print(
            t["id"],
            f"{t['matched']}/{t['labelled']}",
            "wrong:",
            t["wrong"],
            "missing:",
            t["missing"],
            "extra:",
            t["unlabelled"],
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
