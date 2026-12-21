"""Fact extraction with evidence. A fact is only emitted with a quote that occurs on the cited page (cite-or-omit)."""

from __future__ import annotations

import re

from .metrics import COMPILED, METRICS
from .pdf import Document
from .types import Fact

WINDOW_BEFORE = 90
WINDOW_AFTER = 70


def _snap(text: str, i: int, direction: int) -> int:
    """Move i to a word boundary (so quotes do not start or end mid-word)."""
    n = len(text)
    while 0 < i < n and text[i - 1] != " " and text[i] != " ":
        i += direction
    return max(0, min(n, i))


def make_quote(page: str, start: int, end: int) -> str:
    a = _snap(page, max(0, start - WINDOW_BEFORE), 1)
    b = _snap(page, min(len(page), end + WINDOW_AFTER), -1)
    return page[a:b].strip()


def extract_facts(doc: Document, doc_id: str, period: str, metric_ids: list[str]) -> tuple[list[Fact], list[str]]:
    """First match per metric (patterns in catalogue order, then pages in order). Returns (facts, metric ids not found)."""
    facts: list[Fact] = []
    missing: list[str] = []
    for mid in metric_ids:
        if mid not in METRICS:
            missing.append(mid)
            continue
        found: Fact | None = None
        for periods, rx in COMPILED[mid]:
            if periods is not None and period not in periods:
                continue
            for pno, page in enumerate(doc.pages, 1):
                m = rx.search(page)
                if m:
                    found = Fact(mid, m.group(1).strip(), doc_id, pno, make_quote(page, m.start(1), m.end(1)))
                    break
            if found:
                break
        if found:
            facts.append(found)
        else:
            missing.append(mid)
    return facts, missing


def norm_value(v: str) -> str:
    return re.sub(r"\s+", "", v).lower()


def verify_fact(fact: Fact, doc: Document) -> bool:
    """Independent check used for citation validity: page exists, quote on that page, value inside the quote."""
    if not 1 <= fact.page <= doc.n_pages:
        return False
    page = doc.page(fact.page)
    return bool(fact.quote) and fact.quote in page and fact.value in fact.quote
