"""Metric catalogue: what the extractor can find, and the phrasings it looks for in each document family.

Patterns were written after reading the six cached Endeavour documents, so extraction recall on those documents is
in-distribution (see README, "What the numbers do and do not show"). Each pattern captures the value in group 1.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

DM = r"Dan Murphy\S{0,2}s"  # \S not \W: the PDFs use U+02BC, a letter-class apostrophe
MONEY_M = r"(\$[\d,]+ million)"
MONEY_B = r"(\$[\d.]+ billion)"


@dataclass(frozen=True)
class Metric:
    id: str
    label: str
    patterns: tuple[tuple[tuple[str, ...] | None, str], ...]  # (applicable periods or None for any, regex)


def _m(id: str, label: str, *pats: tuple[tuple[str, ...] | None, str]) -> Metric:
    return Metric(id, label, pats)


FY = ("FY26",)
H1 = ("H1F26",)
Q1 = ("Q1F26", "Q1F27")

METRICS: dict[str, Metric] = {
    m.id: m
    for m in [
        _m(
            "group_sales",
            "Group sales",
            (FY, rf"Group sales (?:increased|decreased|fell|rose) by [\d.]+% to {MONEY_B}"),
            (H1, r"Interim dividend per share (\$[\d.]+b)"),
            (("Q1F26",), r"Total first quarter Group sales ([\d,]+) "),
            (("Q1F27",), r"Total Group Sales ([\d,]+) [\d,]+ [\d.]+%"),
        ),
        _m(
            "group_sales_growth",
            "Group sales growth",
            (FY, r"Group sales (?:increased|decreased|fell|rose) by ([\d.]+%) to"),
        ),
        _m(
            "underlying_ebit",
            "Group underlying EBIT",
            (FY, rf"Group underlying EBIT (?:fell|rose|increased|decreased) by [\d.]+% to {MONEY_M}"),
            (H1, rf"Group Underlying EBIT of {MONEY_M}"),
        ),
        _m(
            "underlying_ebit_change",
            "Underlying EBIT change",
            (FY, r"Group underlying EBIT (?:fell|rose|increased|decreased) by ([\d.]+%) to"),
        ),
        _m(
            "underlying_npat",
            "Underlying NPAT",
            (FY, rf"underlying NPAT was {MONEY_M}"),
            (H1, r"Interim dividend per share \$[\d.]+b \$[\d,]+m (\$[\d,]+m) \$[\d,]+m"),
        ),
        _m(
            "statutory_npat",
            "Statutory NPAT",
            (FY, rf"statutory NPAT was {MONEY_M}"),
            (H1, r"Interim dividend per share \$[\d.]+b \$[\d,]+m \$[\d,]+m (\$[\d,]+m)"),
        ),
        _m("final_dividend", "Final dividend", (FY, r"final dividend of ([\d.]+ cents) per share")),
        _m(
            "interim_dividend",
            "Interim dividend",
            (FY, r"interim dividend of ([\d.]+ cents) per share"),
            (H1, r"Interim dividend per share \$[\d.]+b \$[\d,]+m \$[\d,]+m \$[\d,]+m \d+% ([\d.]+c)"),
        ),
        _m("payout_ratio", "Dividend payout ratio", (FY, r"payout ratio of (\d+%)")),
        _m("cash_realisation", "Cash realisation", (FY, r"cash realisation rate of (\d+%)")),
        _m("net_debt", "Net debt", (FY, rf"Net debt (?:increased|decreased) by \$[\d,]+ million to {MONEY_B}")),
        _m(
            "undrawn_facilities",
            "Undrawn committed facilities",
            (FY, rf"{MONEY_M} of undrawn committed debt facilities"),
        ),
        _m(
            "leverage_ratio",
            "Underlying leverage ratio (pre-AASB 16)",
            (FY, r"underlying leverage ratio increased to ([\d.]+x)"),
        ),
        _m(
            "significant_items",
            "Significant items (net expense, pre-tax)",
            (FY, rf"net expense of {MONEY_M} \(pre-tax\) related to Significant Items"),
        ),
        _m(
            "retail_sales",
            "Retail sales",
            (FY + H1, rf"Retail sales (?:increased|decreased) by [\d.]+% to {MONEY_B}"),
            (("Q1F27",), r"\bRetail ([\d,]+) [\d,]+ [\d.]+%"),
        ),
        _m(
            "dm_bws_sales",
            "Dan Murphy's and BWS sales",
            (FY, rf"{DM} and BWS (?:increased|decreased) by [\d.]+% to {MONEY_B}"),
            (("Q1F26",), rf"{DM} and BWS ([\d,]+) [\d,]+ "),
        ),
        _m(
            "comparable_sales_growth",
            "Dan Murphy's and BWS comparable store sales growth",
            (FY, r"comparable store sales growth of ([\d.]+%)"),
        ),
        _m("online_sales", "Online sales", (H1, rf"Online sales grew by [\d.]+% to {MONEY_M}")),
        _m(
            "retail_underlying_ebit",
            "Retail underlying EBIT",
            (FY, rf"Underlying EBIT of {MONEY_M}(?=[^$]{{0,120}}Hotels F26 Hotel sales)"),
            (H1, rf"Retail delivered Underlying EBIT of {MONEY_M}"),
        ),
        _m("hotel_sales", "Hotels sales", (FY + H1, rf"Hotel sales increased by [\d.]+% to {MONEY_B}")),
        _m("hotels_sales", "Hotels sales ($m)", (Q1, r"\bHotels ([\d,]+) [\d,]+ [\d.]+%")),
        _m("hotel_comparable_sales", "Hotels comparable sales growth", (FY, r"comparable sales growing by ([\d.]+%)")),
        _m(
            "hotel_underlying_ebit",
            "Hotels underlying EBIT",
            (FY, rf"Hotels F26 Hotel sales.{{0,1500}}?Underlying EBIT of {MONEY_M}"),
            (H1, rf"Hotels delivered Underlying EBIT of {MONEY_M}"),
        ),
        _m("hotel_ebit_margin", "Hotels EBIT margin", (FY, r"Hotels F26 Hotel sales.{0,900}?EBIT margin of ([\d.]+%)")),
        _m(
            "capex_guidance",
            "F27 capital expenditure guidance",
            (FY, r"Capital expenditure of between (\$[\d,]+ million and \$[\d,]+ million)"),
        ),
        _m("hotel_renewals", "F27 hotel renewals targeted", (FY, r"complete up to (\d+) renewals")),
        _m("new_egms", "F27 new EGMs targeted", (FY, r"install ([\d,]+) new EGMs")),
        _m("pub_plus_members", "pub+ active members", (("Q1F26",), r"over ([\d,]+) active members")),
        _m("team_members", "Team members", (("Q1F26",), r"Our ([\d,]+) team members")),
        _m(
            "dm_net_new_stores",
            "Dan Murphy's net new stores in the quarter",
            (("Q1F27",), rf"{DM} added (\d+ \(net\)) new stores"),
        ),
        _m(
            "bws_net_new_stores",
            "BWS net new stores in the quarter",
            (("Q1F27",), r"BWS added (\d+ \(net\)) new stores"),
        ),
        _m("pub_plus_scan_rate", "pub+ scan rate", (("Q1F27",), r"record (\d+%) scan rate")),
        _m("dan_murphys_stores", "Dan Murphy's stores", (("AR26",), rf"([\d,]+) {DM} stores")),
        _m("bws_stores", "BWS stores", (("AR26",), r"([\d,]+) BWS stores")),
        _m("hotels", "Hotels (venues)", (("AR26",), r"([\d,]+) Hotels \(including")),
        _m("cost_reduction_f27", "F27 cost reduction", (("ID26",), r"~(\$[\d,]+m) in cost reduction across F27")),
    ]
}

COMPILED: dict[str, list[tuple[tuple[str, ...] | None, re.Pattern[str]]]] = {
    k: [(per, re.compile(rx, re.I | re.S)) for per, rx in m.patterns] for k, m in METRICS.items()
}
