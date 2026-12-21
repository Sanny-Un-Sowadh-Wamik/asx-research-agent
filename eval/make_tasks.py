"""20 company-period tasks with hand-labelled expected facts (value, document, page, supporting quote).

Labels were typed from the PDFs by reading them; `python eval/make_tasks.py` fails if any quote is not found on its page, so a label
cannot silently drift from the source. The extractor and agent never see this file.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

DOCS = {
    "FY26": "Endeavour_F26_Full-Year_Profit_Announcement_24_August_2026.pdf",
    "H1F26": "EDV_H1_F26_Profit_Announcement.pdf",
    "Q1F26": "EDV_Q1_F26_Trading_Update.pdf",
    "Q1F27": "Endeavour_Group_Q1_F27_Trading_Update.pdf",
    "AR26": "2026_Endeavour_Group_Annual_Report.pdf",
    "ID26": "2026_Investor_Day_Presentation_FINAL.pdf",
}
# (id, request, [(doc key, page, key, value, quote)])
TASKS = [
    (
        "T01",
        "What were Endeavour Group's group sales for the F26 full year, and how did they change?",
        [
            ("FY26", 2, "group_sales", "$12.2 billion", "Group sales increased by 1.3% to $12.2 billion"),
            ("FY26", 2, "group_sales_growth", "1.3%", "Group sales increased by 1.3% to $12.2 billion"),
        ],
    ),
    (
        "T02",
        "What was Endeavour Group's underlying EBIT for the F26 full year, and how did it change?",
        [
            ("FY26", 2, "underlying_ebit", "$845 million", "Group underlying EBIT fell by 8.7% to $845 million"),
            ("FY26", 2, "underlying_ebit_change", "8.7%", "Group underlying EBIT fell by 8.7% to $845 million"),
        ],
    ),
    (
        "T03",
        "What were underlying and statutory NPAT for Endeavour Group in F26?",
        [
            ("FY26", 2, "underlying_npat", "$363 million", "underlying NPAT was $363 million"),
            ("FY26", 2, "statutory_npat", "$52 million", "Group statutory NPAT was $52 million"),
        ],
    ),
    (
        "T04",
        "What dividends did Endeavour Group declare for F26 and what was the payout ratio?",
        [
            ("FY26", 2, "final_dividend", "1.2 cents", "final dividend of 1.2 cents per share"),
            ("FY26", 2, "interim_dividend", "10.8 cents", "interim dividend of 10.8 cents per share"),
            ("FY26", 2, "payout_ratio", "59%", "dividend payout ratio of 59%"),
        ],
    ),
    (
        "T05",
        "What were cash realisation and net debt at the end of F26 for Endeavour Group?",
        [
            ("FY26", 2, "cash_realisation", "93%", "cash realisation rate of 93%"),
            ("FY26", 2, "net_debt", "$1.9 billion", "Net debt increased by $198 million to $1.9 billion"),
        ],
    ),
    (
        "T06",
        "How did Endeavour Group's Retail business perform in F26?",
        [
            ("FY26", 2, "retail_sales", "$10.0 billion", "Retail sales increased by 0.7% to $10.0 billion"),
            ("FY26", 2, "dm_bws_sales", "$9.8 billion", "increased by 1.0% to $9.8 billion"),
            ("FY26", 2, "comparable_sales_growth", "0.5%", "comparable store sales growth of 0.5%"),
            ("FY26", 3, "retail_underlying_ebit", "$464 million", "Underlying EBIT of $464 million"),
        ],
    ),
    (
        "T07",
        "How did Endeavour Group's Hotels business perform in F26?",
        [
            ("FY26", 3, "hotel_sales", "$2.2 billion", "Hotel sales increased by 4.2% to $2.2 billion"),
            ("FY26", 3, "hotel_comparable_sales", "4.4%", "comparable sales growing by 4.4%"),
            ("FY26", 3, "hotel_underlying_ebit", "$462 million", "Underlying EBIT of $462 million"),
            ("FY26", 3, "hotel_ebit_margin", "21.0%", "EBIT margin of 21.0%"),
        ],
    ),
    (
        "T08",
        "What F27 outlook did Endeavour Group give for capital expenditure, hotel renewals and new gaming machines (EGMs)?",
        [
            (
                "FY26",
                3,
                "capex_guidance",
                "$550 million and $650 million",
                "Capital expenditure of between $550 million and $650 million",
            ),
            ("FY26", 3, "hotel_renewals", "75", "complete up to 75 renewals"),
            ("FY26", 3, "new_egms", "1,900", "install 1,900 new EGMs"),
        ],
    ),
    (
        "T09",
        "What did Endeavour Group say about its debt facilities and leverage at the end of F26?",
        [
            ("FY26", 2, "undrawn_facilities", "$990 million", "$990 million of undrawn committed debt facilities"),
            ("FY26", 2, "leverage_ratio", "1.9x", "underlying leverage ratio increased to 1.9x"),
        ],
    ),
    (
        "T10",
        "What were Endeavour Group's group sales and underlying EBIT in the F26 half year (H1)?",
        [
            (
                "H1F26",
                1,
                "group_sales",
                "$6.7b",
                "Group Sales Group Underlying1 EBIT Group Underlying1 NPAT Group Statutory NPAT Underlying Cash realisation1 Interim dividend per share $6.7b",
            ),
            ("H1F26", 1, "underlying_ebit", "$563 million", "Group Underlying EBIT of $563 million"),
        ],
    ),
    (
        "T11",
        "What were underlying NPAT, statutory NPAT and the interim dividend for Endeavour Group in H1 F26?",
        [
            ("H1F26", 1, "underlying_npat", "$278m", "$6.7b $563m $278m $247m 165% 10.8c"),
            ("H1F26", 1, "statutory_npat", "$247m", "$6.7b $563m $278m $247m 165% 10.8c"),
            ("H1F26", 1, "interim_dividend", "10.8c", "$6.7b $563m $278m $247m 165% 10.8c"),
        ],
    ),
    (
        "T12",
        "How did Endeavour Group's Retail business perform in H1 F26, including online?",
        [
            ("H1F26", 2, "retail_sales", "$5.5 billion", "Total Retail sales increased by 0.2% to $5.5 billion"),
            ("H1F26", 2, "online_sales", "$608 million", "Online sales grew by 35.1% to $608 million"),
            ("H1F26", 2, "retail_underlying_ebit", "$327 million", "Retail delivered Underlying EBIT of $327 million"),
        ],
    ),
    (
        "T13",
        "How did Endeavour Group's Hotels business perform in H1 F26?",
        [
            ("H1F26", 2, "hotel_sales", "$1.2 billion", "Hotel sales increased by 4.4% to $1.2 billion"),
            ("H1F26", 2, "hotel_underlying_ebit", "$275 million", "Hotels delivered Underlying EBIT of $275 million"),
        ],
    ),
    (
        "T14",
        "What did the first-quarter F26 trading update report for Group sales, Dan Murphy's and BWS sales, and Hotels sales?",
        [
            ("Q1F26", 1, "group_sales", "3,091", "Total first quarter Group sales 3,091 3,101"),
            ("Q1F26", 1, "dm_bws_sales", "2,442", "Dan Murphy's and BWS 2,442 2,466"),
            ("Q1F26", 1, "hotels_sales", "592", "Hotels 592 567 4.4%"),
        ],
    ),
    (
        "T15",
        "What did Endeavour Group say about pub+ members and team size in its Q1 F26 update?",
        [
            ("Q1F26", 2, "pub_plus_members", "560,000", "over 560,000 active members"),
            ("Q1F26", 2, "team_members", "30,000", "Our 30,000 team members"),
        ],
    ),
    (
        "T16",
        "What were Endeavour Group's Q1 F27 Group sales, Retail sales and Hotels sales?",
        [
            ("Q1F27", 1, "group_sales", "3,178", "Total Group Sales 3,178 3,091 2.8%"),
            ("Q1F27", 1, "retail_sales", "2,575", "Retail 2,575 2,499 3.0%"),
            ("Q1F27", 1, "hotels_sales", "603", "Hotels 603 592 1.9%"),
        ],
    ),
    (
        "T17",
        "How many net new Dan Murphy's stores and net new BWS stores, and what pub+ scan rate, did Endeavour Group report in its Q1 F27 update?",
        [
            ("Q1F27", 1, "dm_net_new_stores", "3 (net)", "Dan Murphy's added 3 (net) new stores"),
            ("Q1F27", 1, "bws_net_new_stores", "2 (net)", "BWS added 2 (net) new stores"),
            ("Q1F27", 1, "pub_plus_scan_rate", "38%", "record 38% scan rate"),
        ],
    ),
    (
        "T18",
        "What was the effect of significant items on Endeavour Group's F26 result?",
        [
            (
                "FY26",
                2,
                "significant_items",
                "$372 million",
                "net expense of $372 million (pre-tax) related to Significant Items",
            ),
            ("FY26", 2, "statutory_npat", "$52 million", "Group statutory NPAT was $52 million"),
        ],
    ),
    (
        "T19",
        "How many Dan Murphy's stores, BWS stores and Hotels does Endeavour Group have in its 2026 annual report?",
        [
            ("AR26", 4, "dan_murphys_stores", "288", "288 Dan Murphy's stores"),
            ("AR26", 4, "bws_stores", "1,451", "1,451 BWS stores"),
            ("AR26", 4, "hotels", "351", "351 Hotels (including four managed clubs)"),
        ],
    ),
    (
        "T20",
        "What cost reduction did Endeavour Group target for F27 at its 2026 investor day?",
        [("ID26", 12, "cost_reduction_f27", "$100m", "~$100m in cost reduction across F27")],
    ),
]


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s)


def build(raw: Path = Path("data/raw")) -> list[dict]:
    sys.path.insert(0, "src")
    from asxagent.pdf import load_pdf

    cache: dict[str, object] = {}
    out = []
    for tid, req, facts in TASKS:
        rows = []
        for dk, page, key, value, quote in facts:
            doc = cache.setdefault(dk, load_pdf(raw / DOCS[dk]))
            text = doc.page(page)  # type: ignore[attr-defined]
            if norm(quote) not in text:
                raise SystemExit(f"{tid}: quote not on page {page} of {DOCS[dk]}: {quote!r}")
            if norm(value) not in norm(quote) and key != "dividend_payout_dummy":
                raise SystemExit(f"{tid}: value {value!r} not inside quote {quote!r}")
            rows.append({"key": key, "value": value, "doc": DOCS[dk], "page": page, "quote": quote})
        out.append({"id": tid, "request": req, "ticker": "EDV", "facts": rows})
    return out


if __name__ == "__main__":
    tasks = build()
    Path("eval/tasks.json").write_text(json.dumps(tasks, indent=1), encoding="utf8")
    print(
        len(tasks), "tasks,", sum(len(t["facts"]) for t in tasks), "labelled facts, all quotes verified on their pages"
    )
