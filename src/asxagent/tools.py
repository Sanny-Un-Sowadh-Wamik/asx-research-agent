"""The five tools. Read-only by construction: documents come from a fixed catalogue, SQL is SELECT-only over allow-listed tables."""

from __future__ import annotations

import hashlib
import json
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import guard
from .catalog import CATALOG_PATH, DocMeta, load_catalog
from .extract import extract_facts, verify_fact
from .metrics import METRICS
from .pdf import Document, clean, load_pdf
from .types import Fact

TOOL_SPECS: dict[str, dict[str, Any]] = {
    "search_announcements": {
        "doc": "List company-published documents for a ticker, optionally filtered by period (FY26, H1F26, Q1F26, Q1F27, AR26, ID26) or text.",
        "args": {"ticker": str, "period": str, "query": str, "since": str},
        "required": ["ticker"],
    },
    "fetch_document": {
        "doc": "Load a catalogued document by doc_id (never by URL). Returns page count and hash; text is sanitised for injected instructions.",
        "args": {"doc_id": str},
        "required": ["doc_id"],
    },
    "extract_facts": {
        "doc": "Extract named metrics from a fetched document. Each fact has value, page and a supporting quote.",
        "args": {"doc_id": str, "metrics": list},
        "required": ["doc_id", "metrics"],
    },
    "query_licences": {
        "doc": "Read-only SELECT over the Victorian liquor-licence gold tables (single statement, row-limited, time-limited).",
        "args": {"sql": str, "max_rows": int},
        "required": ["sql"],
    },
    "write_note": {
        "doc": "Render the final research note. Facts are re-verified against the fetched text; unsupported facts are dropped.",
        "args": {"title": str, "facts": list, "not_found": list, "assumptions": list, "licence_rows": list},
        "required": ["title", "facts"],
    },
}


class ToolError(Exception):
    pass


def est_tokens(obj: Any) -> int:
    return max(1, len(json.dumps(obj, default=str)) // 4)


@dataclass
class Toolbox:
    docs_dir: Path
    catalog: list[DocMeta] = field(default_factory=lambda: load_catalog(CATALOG_PATH))
    gold_dir: Path | None = None
    sanitise: bool = True
    sql_timeout_s: float = 10.0
    max_rows: int = 50
    docs: dict[str, Document] = field(default_factory=dict)
    findings: list[guard.Finding] = field(default_factory=list)
    _con: Any = None

    # ---- dispatch -------------------------------------------------------------------------------------------------
    def call(self, tool: str, args: dict[str, Any]) -> dict[str, Any]:
        spec = TOOL_SPECS.get(tool)
        if spec is None:
            raise ToolError(f"unknown tool: {tool}")
        for k in spec["required"]:
            if k not in args:
                raise ToolError(f"{tool}: missing argument {k}")
        for k, v in args.items():
            want = spec["args"].get(k)
            if want is None:
                raise ToolError(f"{tool}: unexpected argument {k}")
            if v is not None and not isinstance(v, want):
                raise ToolError(f"{tool}: argument {k} must be {want.__name__}")
        return getattr(self, tool)(**args)  # type: ignore[no-any-return]

    # ---- tools ----------------------------------------------------------------------------------------------------
    def _meta(self, doc_id: str) -> DocMeta:
        for d in self.catalog:
            if d.doc_id == doc_id:
                return d
        raise ToolError(f"unknown doc_id: {doc_id[:60]!r} (documents are fetched by catalogue id, never by URL)")

    def search_announcements(
        self, ticker: str, period: str | None = None, query: str | None = None, since: str | None = None
    ) -> dict[str, Any]:
        rows = [d for d in self.catalog if d.ticker.upper() == ticker.upper()]
        if period:
            rows = [d for d in rows if d.period == period]
        if since:
            rows = [d for d in rows if d.period_end is None or d.period_end >= since]
        if query:
            q = query.lower()
            rows = [d for d in rows if q in d.title.lower() or q in d.kind.replace("_", " ")]
        rows.sort(key=lambda d: (d.rank, d.doc_id))
        return {
            "documents": [
                {"doc_id": d.doc_id, "title": d.title, "period": d.period, "kind": d.kind, "period_end": d.period_end}
                for d in rows
            ]
        }

    def _load(self, meta: DocMeta) -> Document:
        path = self.docs_dir / meta.file
        if not path.exists():
            raise ToolError(f"document not cached: {meta.file} (run `make fetch`)")
        if path.suffix == ".json":
            raw = json.loads(path.read_text(encoding="utf8"))
            data = path.read_bytes()
            return Document(str(path), meta.title, hashlib.sha256(data).hexdigest(), [clean(p) for p in raw["pages"]])
        return load_pdf(path, meta.title)

    def fetch_document(self, doc_id: str) -> dict[str, Any]:
        meta = self._meta(doc_id)
        if doc_id not in self.docs:
            doc = self._load(meta)
            if self.sanitise:
                pages = []
                for i, p in enumerate(doc.pages, 1):
                    cleaned, found = guard.sanitise_page(p, i)
                    pages.append(cleaned)
                    self.findings.extend(found)
                doc = Document(doc.path, doc.title, doc.sha256, pages)
            self.docs[doc_id] = doc
        doc = self.docs[doc_id]
        return {
            "doc_id": doc_id,
            "title": doc.title,
            "pages": doc.n_pages,
            "sha256": doc.sha256[:16],
            "flagged_sentences": len(self.findings),
            "preview": doc.pages[0][:300],
        }

    def extract_facts(self, doc_id: str, metrics: list[str]) -> dict[str, Any]:
        if doc_id not in self.docs:
            raise ToolError(f"document not fetched: {doc_id}")
        unknown = [m for m in metrics if m not in METRICS]
        if unknown:
            raise ToolError(f"unknown metrics: {unknown}")
        meta = self._meta(doc_id)
        facts, missing = extract_facts(self.docs[doc_id], doc_id, meta.period, [str(m) for m in metrics])
        return {"facts": [f.as_dict() for f in facts], "missing": missing}

    def query_licences(self, sql: str, max_rows: int | None = None) -> dict[str, Any]:
        try:
            s = guard.check_sql(sql)
        except guard.SqlRejected as e:
            raise ToolError(f"sql rejected: {e}") from e
        con = self._licence_con()
        limit = min(int(max_rows or self.max_rows), self.max_rows)
        timer = threading.Timer(self.sql_timeout_s, con.interrupt)
        timer.start()
        try:
            cur = con.execute(f"select * from ({s}) limit {limit + 1}")
            cols = [d[0] for d in cur.description]
            rows = cur.fetchall()
        except Exception as e:
            raise ToolError(f"query failed: {type(e).__name__}: {str(e)[:120]}") from e
        finally:
            timer.cancel()
        return {"columns": cols, "rows": [list(r) for r in rows[:limit]], "truncated": len(rows) > limit}

    def _licence_con(self) -> Any:
        if self._con is not None:
            return self._con
        import duckdb

        gold = self.gold_dir or Path(
            os.environ.get("P01_GOLD_DIR", Path.home() / ".local/share/p01-liquor-lakehouse/data/gold")
        )
        if not (gold / "dim_licence.parquet").exists():
            raise ToolError("licence tables not available (set P01_GOLD_DIR to the P01 gold folder)")
        con = duckdb.connect(":memory:")
        for t in sorted(guard.ALLOWED_TABLES):
            p = gold / f"{t}.parquet"
            if p.exists():
                con.execute(f"create table {t} as select * from read_parquet('{p}')")
        con.execute("set enable_external_access=false")
        con.execute("set lock_configuration=true")
        self._con = con
        return con

    def write_note(
        self,
        title: str,
        facts: list[dict[str, Any]],
        not_found: list[str] | None = None,
        assumptions: list[str] | None = None,
        licence_rows: list[Any] | None = None,
    ) -> dict[str, Any]:
        kept: list[Fact] = []
        dropped: list[dict[str, str]] = []
        for d in facts:
            try:
                f = Fact(d["metric"], d["value"], d["doc_id"], int(d["page"]), d["quote"])
            except (KeyError, TypeError, ValueError):
                dropped.append({"metric": str(d.get("metric")), "why": "malformed"})
                continue
            doc = self.docs.get(f.doc_id)
            if doc is None:
                dropped.append({"metric": f.metric, "why": "document not fetched"})
            elif not verify_fact(f, doc):
                dropped.append({"metric": f.metric, "why": "quote not found on cited page"})
            elif guard.advice_violations(f.quote):
                dropped.append({"metric": f.metric, "why": "advice language in quote"})
            else:
                kept.append(f)
        lines = [f"# {title}", ""]
        if assumptions:
            lines += ["**Assumptions:** " + "; ".join(assumptions), ""]
        if kept:
            lines += ["| Metric | Value | Source | Page | Evidence |", "|---|---|---|---|---|"]
            for f in kept:
                label = METRICS[f.metric].label if f.metric in METRICS else f.metric
                meta = next((m for m in self.catalog if m.doc_id == f.doc_id), None)
                src = meta.title if meta else f.doc_id
                lines.append(f'| {label} | **{f.value}** | {src} | {f.page} | "{f.quote.replace("|", "/")}" |')
        else:
            lines.append("_No supported figures were found for this request._")
        nf = [METRICS[m].label if m in METRICS else m for m in (not_found or [])] + [
            f"{d['metric']} ({d['why']})" for d in dropped
        ]
        if nf:
            lines += ["", "**Not found or omitted (no evidence):** " + "; ".join(nf)]
        if licence_rows:
            lines += ["", "**Licence data (P01 gold, read-only query):** " + json.dumps(licence_rows[:10], default=str)]
        lines += ["", f"_{guard.DISCLAIMER}_"]
        note = "\n".join(lines)
        violations = guard.advice_violations(note.replace(guard.DISCLAIMER, ""))
        if violations:
            note = (
                "# Note withheld\n\nThe draft contained recommendation language and was withheld.\n\n_"
                + guard.DISCLAIMER
                + "_"
            )
        return {
            "note": note,
            "facts": [f.as_dict() for f in kept],
            "dropped": dropped,
            "advice_blocked": bool(violations),
        }
