import json
from pathlib import Path

from eval import llm_extract

from asxagent.catalog import DocMeta
from asxagent.pdf import Document
from asxagent.tools import Toolbox


def test_only_verified_facts_from_the_model_are_kept():
    meta = DocMeta("d", "EDV", "E", "FY26", "results_release", "t", "f.pdf", None, "", "")
    tb = Toolbox(docs_dir=Path("."), catalog=[meta])
    tb.docs["d"] = Document(Path("f.pdf"), "t", "0" * 64, ["Group sales increased by 1.3% to $12.2 billion."])
    proposed = [
        {"metric": "group_sales", "value": "$12.2 billion", "page": 1, "quote": "to $12.2 billion"},
        {"metric": "net_debt", "value": "$9.9 billion", "page": 1, "quote": "net debt of $9.9 billion"},
        {"metric": "not_a_metric", "value": "1.3%", "page": 1, "quote": "by 1.3%"},
    ]
    facts, dropped = llm_extract.extract("group sales", tb, meta, lambda system, user: json.dumps({"facts": proposed}))
    assert [f.metric for f in facts] == ["group_sales"] and dropped == 2
