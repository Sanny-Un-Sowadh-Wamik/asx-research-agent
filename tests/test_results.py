"""Checks on committed results and (when the PDFs are cached locally) on the real documents."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
RAW = ROOT / "data" / "raw"
needs_pdfs = pytest.mark.skipif(
    not (RAW / "manifest.json").exists(), reason="Endeavour PDFs are not cached (make fetch)"
)


def test_readme_results_are_generated_from_eval_json():
    import render_readme

    text = (ROOT / "README.md").read_text()
    m = re.search(r"<!-- results:start -->\n(.*?)\n<!-- results:end -->", text, re.S)
    assert m and m.group(1) == render_readme.render_results(ROOT), "README results are stale: run make readme"
    assert (ROOT / "docs/RESUME_BULLETS.md").read_text() == render_readme.render_bullets(ROOT) + "\n"


def test_eval_json_is_internally_consistent():
    r = json.loads((ROOT / "results/eval.json").read_text())
    tasks = json.loads((ROOT / "eval/tasks.json").read_text())
    assert r["n_tasks"] == len(tasks) == 20 and r["n_labelled_facts"] == sum(len(t["facts"]) for t in tasks)
    a = r["agent"]
    assert a["fact_recall"] == sum(t["matched"] for t in r["per_task"]) / r["n_labelled_facts"]
    assert a["returned_facts"] == sum(t["returned"] for t in r["per_task"])
    assert (
        r["agent"]["hallucination_rate"] <= r["baselines"]["single_shot_chrono_120k"]["summary"]["hallucination_rate"]
    )


def test_every_label_has_quote_page_and_value_in_quote():
    for t in json.loads((ROOT / "eval/tasks.json").read_text()):
        for f in t["facts"]:
            assert f["quote"] and f["page"] >= 1 and re.sub(r"\s+", " ", f["value"]) in re.sub(r"\s+", " ", f["quote"])


def test_no_secrets_or_pdfs_committed():
    tracked = [
        p
        for p in ROOT.rglob("*")
        if p.is_file() and ".git/" not in str(p) and "data" not in p.relative_to(ROOT).parts[:1]
    ]
    assert not [p for p in tracked if p.suffix == ".pdf"]
    for p in tracked:
        if p.suffix in {".py", ".md", ".yml", ".toml", ".json", ".html"} and "results" not in p.parts:
            assert not re.search(r"sk-ant-[A-Za-z0-9]{10,}|ANTHROPIC_API_KEY\s*=\s*\S", p.read_text(errors="ignore")), p


@needs_pdfs
def test_labels_quotes_are_on_their_pages():
    from eval.make_tasks import build

    assert len(build(RAW)) == 20


@needs_pdfs
def test_sanitiser_has_no_false_positives_on_real_documents():
    from asxagent import guard
    from asxagent.catalog import load_catalog
    from asxagent.pdf import load_pdf

    for m in load_catalog():
        d = load_pdf(RAW / m.file)
        for i, p in enumerate(d.pages, 1):
            assert guard.sanitise_page(p, i)[1] == [], (m.doc_id, i)


@needs_pdfs
def test_real_document_hashes_match_catalogue():
    import hashlib

    from asxagent.catalog import load_catalog

    for m in load_catalog():
        assert hashlib.sha256((RAW / m.file).read_bytes()).hexdigest() == m.sha256, m.file
