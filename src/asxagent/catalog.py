"""Document catalogue: the company-published documents the agent may read (see DATA_SOURCES.md for why not ASX itself)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

CATALOG_PATH = Path(__file__).with_name("catalog.json")
KIND_RANK = {"results_release": 0, "trading_update": 0, "presentation": 1, "annual_report": 2}


@dataclass(frozen=True)
class DocMeta:
    doc_id: str
    ticker: str
    company: str
    period: str
    kind: str
    title: str
    file: str
    period_end: str | None
    source_url: str
    sha256: str

    @property
    def rank(self) -> int:
        return KIND_RANK.get(self.kind, 3)


def load_catalog(path: Path = CATALOG_PATH) -> list[DocMeta]:
    rows = json.loads(path.read_text(encoding="utf8"))
    return [DocMeta(**{k: r[k] for k in DocMeta.__dataclass_fields__}) for r in rows]
