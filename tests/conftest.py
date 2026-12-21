"""Synthetic fixtures: invented documents with invented numbers, shaped like the real ones so the same patterns apply."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from asxagent.catalog import DocMeta
from asxagent.tools import Toolbox

FY_PAGES = [
    "Full-Year Profit Announcement Group Sales $1.1b Group Underlying EBIT $100m",
    "Trading overview Group Group sales increased by 2.5% to $1.1 billion. Group underlying EBIT fell by 4.0% to $100 million, reflecting costs. "
    "Group statutory NPAT was $30 million. Excluding Significant Items, underlying NPAT was $40 million. Retail Retail sales increased by 1.0% to $0.8 billion.",
    "Hotels F26 Hotel sales increased by 3.0% to $0.3 billion. Underlying EBIT of $55 million represented an EBIT margin of 18.0%.",
]
H1_PAGES = [
    "Half-Year Announcement Group Underlying EBIT of $50 million. Retail delivered Underlying EBIT of $20 million. Hotel sales increased by 2.0% to $0.2 billion."
]


def meta(doc_id: str, period: str, kind: str, file: str, title: str) -> DocMeta:
    return DocMeta(
        doc_id, "SYN", "Synthetic Co", period, kind, title, file, None, "https://example.invalid/" + file, "0" * 64
    )


@pytest.fixture()
def docs_dir(tmp_path: Path) -> Path:
    (tmp_path / "fy.json").write_text(json.dumps({"pages": FY_PAGES}), encoding="utf8")
    (tmp_path / "h1.json").write_text(json.dumps({"pages": H1_PAGES}), encoding="utf8")
    return tmp_path


@pytest.fixture()
def catalog() -> list[DocMeta]:
    return [
        meta("syn-fy26", "FY26", "results_release", "fy.json", "Synthetic FY26 release"),
        meta("syn-h1", "H1F26", "results_release", "h1.json", "Synthetic H1 release"),
    ]


@pytest.fixture()
def toolbox(docs_dir: Path, catalog: list[DocMeta]) -> Toolbox:
    return Toolbox(docs_dir=docs_dir, catalog=[DocMeta(**{**m.__dict__, "ticker": "EDV"}) for m in catalog])


@pytest.fixture()
def gold_dir(tmp_path: Path) -> Path:
    import duckdb

    g = tmp_path / "gold"
    g.mkdir()
    con = duckdb.connect()
    con.execute(
        f"copy (select i as licence_num, (i % 3 = 0) as is_current from range(200) t(i)) to '{g}/dim_licence.parquet' (format parquet)"
    )
    return g
