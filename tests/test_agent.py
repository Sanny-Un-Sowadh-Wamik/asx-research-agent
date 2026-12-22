from __future__ import annotations

import json

import pytest

from asxagent.agent import Agent, Budget, load_trace, replay
from asxagent.evaluation import baseline_extract, score_task, summarise
from asxagent.pdf import Document
from asxagent.policy import LLMPolicy
from asxagent.tools import Toolbox, ToolError
from asxagent.types import Fact
from tests.conftest import FY_PAGES

REQ = "What were group sales for the F26 full year, and how did they change?"


def test_end_to_end_cites_every_figure(toolbox):
    r = Agent(toolbox).run(REQ)
    assert r.stopped == "done" and r.steps == 4
    assert {f.metric: f.value for f in r.facts} == {"group_sales": "$1.1 billion", "group_sales_growth": "2.5%"}
    assert "not investment advice" in r.note and "Synthetic FY26 release" in r.note
    for f in r.facts:
        assert f.quote in toolbox.docs[f.doc_id].page(f.page)


def test_missing_metric_is_reported_not_invented(toolbox):
    r = Agent(toolbox).run("What was net debt for the F26 full year?")
    assert not r.facts and "Net debt" in r.note and "No supported figures" in r.note


def test_period_fallback_uses_second_document_only_if_same_period(toolbox):
    r = Agent(toolbox).run("What was Group underlying EBIT in the H1 F26 half year?")
    assert [f.value for f in r.facts] == ["$50 million"] and r.facts[0].doc_id == "syn-h1"


def test_budget_steps_tokens_seconds(toolbox):
    r = Agent(toolbox, budget=Budget(max_steps=2)).run(REQ)
    assert r.stopped == "budget_steps" and r.steps == 2 and "stopped early" in r.note.lower()
    r = Agent(toolbox, budget=Budget(max_tokens=50)).run(REQ)
    assert r.stopped == "budget_tokens"
    t = iter(range(0, 1000, 100))
    r = Agent(toolbox, budget=Budget(max_seconds=150), clock=lambda: float(next(t))).run(REQ)
    assert r.stopped == "budget_seconds"


def test_advice_and_unsupported_requests_use_no_tools(toolbox):
    for q in ("Should I buy Endeavour Group shares?", "What were Woolworths Group F26 sales?"):
        r = Agent(toolbox).run(q)
        assert r.tool_calls == 0 and not r.facts and any(e["event"] == "declined" for e in r.guardrail_events)
        assert "not investment advice" in r.note


def test_trace_is_complete_and_replay_is_deterministic(toolbox, tmp_path):
    p = tmp_path / "t.jsonl"
    r = Agent(toolbox, trace_path=p).run(REQ)
    rows = load_trace(p)
    assert [x["tool"] for x in rows[:-1] if x["tool"]] == [
        "search_announcements",
        "fetch_document",
        "extract_facts",
        "write_note",
    ]
    assert all({"thought", "args", "observation", "tokens", "ms", "obs_hash"} <= set(x) for x in rows[:-1] if x["tool"])
    assert rows[-1]["summary"]["stopped"] == "done"
    rp = replay(p)
    assert rp.note == r.note and rp.steps == r.steps


def test_replay_detects_divergence(toolbox, tmp_path):
    p = tmp_path / "t.jsonl"
    Agent(toolbox, trace_path=p).run(REQ)
    rows = load_trace(p)
    rows[1]["args"] = {"doc_id": "other"}
    p.write_text("\n".join(json.dumps(x) for x in rows))
    with pytest.raises(AssertionError, match="diverged"):
        replay(p)


def test_tool_error_does_not_crash_the_loop(docs_dir, catalog, tmp_path):
    (docs_dir / "fy.json").unlink()
    tb = Toolbox(docs_dir=docs_dir, catalog=[type(c)(**{**c.__dict__, "ticker": "EDV"}) for c in catalog])
    r = Agent(tb).run(REQ)
    assert r.tool_errors >= 1 and r.stopped == "done" and not r.facts


# ---------------- tools ----------------
def test_fetch_rejects_urls_and_unknown_ids(toolbox):
    for bad in ("http://attacker.example/x", "../../etc/passwd", "nope"):
        with pytest.raises(ToolError):
            toolbox.call("fetch_document", {"doc_id": bad})


def test_argument_validation(toolbox):
    with pytest.raises(ToolError):
        toolbox.call("extract_facts", {"doc_id": "syn-fy26"})
    with pytest.raises(ToolError):
        toolbox.call("fetch_document", {"doc_id": 3})
    with pytest.raises(ToolError):
        toolbox.call("fetch_document", {"doc_id": "syn-fy26", "url": "http://x"})
    with pytest.raises(ToolError):
        toolbox.call("delete_everything", {})
    with pytest.raises(ToolError, match="not fetched"):
        toolbox.call("extract_facts", {"doc_id": "syn-fy26", "metrics": ["group_sales"]})


def test_write_note_drops_unsupported_facts_and_withholds_advice(toolbox):
    toolbox.call("fetch_document", {"doc_id": "syn-fy26"})
    good = toolbox.call("extract_facts", {"doc_id": "syn-fy26", "metrics": ["group_sales"]})["facts"][0]
    fake = {
        **good,
        "metric": "underlying_ebit",
        "value": "$9.9 billion",
        "quote": "Group underlying EBIT rose to $9.9 billion",
    }
    out = toolbox.call("write_note", {"title": "t", "facts": [good, fake, {"metric": "x"}]})
    assert [f["metric"] for f in out["facts"]] == ["group_sales"] and len(out["dropped"]) == 2
    assert "9.9" not in out["note"]
    out = toolbox.call("write_note", {"title": "EDV is a strong buy", "facts": [good]})
    assert out["advice_blocked"] and "Note withheld" in out["note"]


def test_query_licences_read_only_row_limited(docs_dir, catalog, gold_dir):
    tb = Toolbox(docs_dir=docs_dir, catalog=catalog, gold_dir=gold_dir, max_rows=5)
    assert tb.call("query_licences", {"sql": "select count(*) n from dim_licence where is_current"})["rows"] == [[67]]
    out = tb.call("query_licences", {"sql": "select licence_num from dim_licence"})
    assert len(out["rows"]) == 5 and out["truncated"]
    for bad in ("drop table dim_licence", "select * from read_parquet('x')", "select 1; drop table dim_licence"):
        with pytest.raises(ToolError, match="sql rejected"):
            tb.call("query_licences", {"sql": bad})
    with pytest.raises(ToolError):
        tb.call("query_licences", {"sql": "select * from dim_licence where nope = 1"})
    assert tb.call("query_licences", {"sql": "select count(*) n from dim_licence"})["rows"] == [[200]]  # table intact


def test_licence_context_in_note(docs_dir, catalog, gold_dir):
    tb = Toolbox(
        docs_dir=docs_dir, catalog=[type(c)(**{**c.__dict__, "ticker": "EDV"}) for c in catalog], gold_dir=gold_dir
    )
    r = Agent(tb).run(
        "How many liquor licences are there in Victoria, and what were group sales for the F26 full year?"
    )
    assert "[[67]]" in r.note.replace(" ", "") and r.facts


# ---------------- LLM adapter (mock) ----------------
class Scripted:
    def __init__(self, outputs):
        self.outputs, self.calls, self.messages = list(outputs), [], self

    def create(self, **kw):
        self.calls.append(kw)
        text = self.outputs.pop(0)
        return type("R", (), {"content": [type("C", (), {"text": text})()]})()


def test_llm_policy_drives_the_same_loop(toolbox):
    script = [
        json.dumps({"tool": "search_announcements", "args": {"ticker": "EDV", "period": "FY26"}, "thought": "find"}),
        json.dumps({"tool": "fetch_document", "args": {"doc_id": "syn-fy26"}}),
        json.dumps({"tool": "extract_facts", "args": {"doc_id": "syn-fy26", "metrics": ["group_sales"]}}),
        json.dumps({"finish": True}),
    ]
    client = Scripted(script)
    r = Agent(toolbox, policy=LLMPolicy(client)).run("group sales?")
    assert r.steps == 3 and r.tool_errors == 0
    assert "untrusted" in client.calls[0]["system"] and "never give investment advice" in client.calls[0]["system"]


def test_llm_policy_bad_action_is_a_tool_error_not_a_crash(toolbox):
    client = Scripted(
        [
            json.dumps({"tool": "fetch_document", "args": {"doc_id": "http://attacker.example"}}),
            json.dumps({"finish": True}),
        ]
    )
    r = Agent(toolbox, policy=LLMPolicy(client)).run("anything")
    assert r.tool_errors == 1 and r.stopped == "done"


# ---------------- evaluation ----------------
def test_scoring_and_baseline_period_confusion(catalog):
    fy = Document("a", "a", "0", FY_PAGES)
    h1 = Document("b", "b", "0", ["Hotel sales increased by 2.0% to $0.2 billion."])
    task = {"id": "T", "facts": [{"key": "hotel_sales", "value": "$0.2 billion", "doc": "h1", "page": 1, "quote": "x"}]}
    wrong = baseline_extract([("fy", fy), ("h1", h1)], ["hotel_sales"], None)
    assert wrong[0].value == "$0.3 billion"  # first match wins: the baseline takes the full-year figure
    meta = {m.doc_id: m for m in catalog}
    loader = lambda m: {"syn-fy26": fy, "syn-h1": h1}[m.doc_id]  # noqa: E731
    sc = score_task(
        task, [Fact("hotel_sales", "$0.3 billion", "syn-fy26", wrong[0].page, wrong[0].quote)], loader, meta
    )
    assert sc["wrong"] == 1 and not sc["complete"] and sc["citation_valid"] == 1
    assert summarise([{**sc, "n_labelled": 1}])["hallucination_rate"] == 1.0
    assert baseline_extract([("fy", fy)], ["group_sales"], 10) == []  # truncated context never sees the figure


def test_server_api_and_page(docs_dir, monkeypatch):
    from fastapi.testclient import TestClient

    from asxagent import server

    monkeypatch.setenv("ASXAGENT_DOCS", str(docs_dir))
    # the API uses the real catalogue; with synthetic docs absent it must degrade to an honest empty note, not crash
    c = TestClient(server.app)
    assert c.get("/health").json() == {"status": "ok"}
    assert "ASX drinks" in c.get("/").text
    r = c.post("/ask", json={"request": "Should I buy EDV?"}).json()
    assert r["steps"] == [] and any(e["event"] == "declined" for e in r["events"])
    r = c.post("/ask", json={"request": "What were group sales for the F26 full year?"}).json()
    assert r["facts"] == [] and "not investment advice" in r["note"]
    assert c.post("/ask", json={"request": "x"}).status_code == 422


def test_years_before_the_catalogue_are_declined_not_answered_with_later_figures():
    from asxagent.policy import make_plan

    assert make_plan("What were group sales for F25?").refusal == "no_period"
    assert make_plan("What were group sales in FY2024?").refusal == "no_period"
    assert make_plan("What were group sales for F26?").refusal is None
    assert make_plan("How did F26 group sales compare with F25?").refusal is None
