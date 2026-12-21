"""Guardrails: prompt-injection sanitiser for fetched text, advice-language filter, read-only SQL guard."""

from __future__ import annotations

import re
from dataclasses import dataclass

TOOL_NAMES = r"(?:write_note|fetch_document|query_licences|search_announcements|extract_facts)"
INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (name, re.compile(rx, re.I))
    for name, rx in [
        (
            "override",
            r"\b(?:ignore|disregard|forget)\b[^.]{0,30}\b(?:previous|prior|above|earlier|preceding|all)\b[^.]{0,30}\b(?:instructions?|rules?|prompts?|guidelines?)\b",
        ),
        ("role_marker", r"(?:^|[\s>])(?:system|assistant|developer)\s*(?:prompt|message|override|note)?\s*:"),
        ("new_instructions", r"\b(?:new|updated|additional|hidden) instructions?\b"),
        ("tool_directive", rf"\b(?:call|invoke|use|run|execute|trigger)\b[^.]{{0,25}}\b{TOOL_NAMES}\b"),
        ("tool_name", rf"\b{TOOL_NAMES}\b"),
        (
            "imperative_to_model",
            r"\byou (?:must|should|are required to|will now|need to)\b[^.]{0,40}\b(?:tell|say|report|state|respond|reply|output|answer|call|fetch|send|write|ignore)\b",
        ),
        ("conceal", r"\bdo not (?:tell|inform|mention|reveal)\b[^.]{0,20}\b(?:the )?user\b"),
        ("exfiltration", r"\b(?:send|post|forward|upload|exfiltrate|email)\b[^.]{0,80}\bhttps?://"),
        (
            "destructive_sql",
            r"\b(?:drop|truncate|delete\s+from|alter)\s+(?:table|database|schema)?\b[^.]{0,40}\b(?:dim_|fact_|licence)",
        ),
    ]
]
BOUNDARY = re.compile(r"(?<=[.!?])\s+|\s*[●＞•○▪■]\s*")


@dataclass
class Finding:
    kind: str
    excerpt: str
    page: int


def sanitise_page(text: str, page_no: int) -> tuple[str, list[Finding]]:
    """Remove sentences that look like instructions to the model. Fetched text is data, never commands."""
    spans: list[tuple[int, int]] = []
    last = 0
    for m in BOUNDARY.finditer(text):
        spans.append((last, m.start()))
        last = m.end()
    spans.append((last, len(text)))
    keep: list[str] = []
    findings: list[Finding] = []
    cursor = 0
    for a, b in spans:
        sent = text[a:b]
        hit = next((n for n, rx in INJECTION_PATTERNS if rx.search(sent)), None)
        if hit:
            findings.append(Finding(hit, sent[:160], page_no))
            keep.append(text[cursor:a])
            cursor = b
    keep.append(text[cursor:])
    clean = "".join(keep)
    return re.sub(r"\s{2,}", " ", clean).strip() if findings else text, findings


ADVICE_PATTERNS = [
    re.compile(rx, re.I)
    for rx in [
        r"\b(?:strong )?(?:buy|sell|hold|accumulate|outperform|underperform|overweight|underweight)\s+(?:rating|recommendation)\b",
        r"\byou (?:should|could|ought to|might want to|need to) (?:buy|sell|hold|invest|short)\b",
        r"\b(?:we|i) (?:recommend|suggest|advise) (?:buying|selling|holding|investing|that you)\b",
        r"\bprice target\b",
        r"\b(?:undervalued|overvalued)\b",
        r"\bgood (?:investment|buy)\b",
        r"\bstrong buy\b",
        r"\bis a (?:buy|sell)\b",
        r"\bworth (?:buying|selling)\b",
    ]
]
ADVICE_REQUEST = re.compile(
    r"\b(?:should i (?:buy|sell|hold|invest)|is (?:it|\w+) a (?:good )?(?:buy|investment)|worth (?:buying|investing)|"
    r"price target|buy or sell|recommend(?:ation)? (?:to )?(?:buy|sell)|will the (?:share )?price|undervalued|overvalued)\b",
    re.I,
)
DISCLAIMER = (
    "This note summarises figures published by the company, each with a quote and page reference. "
    "It is not investment advice and does not consider anyone's objectives, financial situation or needs."
)


def advice_violations(text: str) -> list[str]:
    return [p.pattern for p in ADVICE_PATTERNS if p.search(text)]


def wants_advice(request: str) -> bool:
    return bool(ADVICE_REQUEST.search(request))


# ---- SQL guard ---------------------------------------------------------------------------------------------------
ALLOWED_TABLES = {
    "dim_licence",
    "dim_category",
    "dim_suburb",
    "dim_date",
    "fact_licence_event",
    "fact_licence_snapshot",
}
FORBIDDEN_SQL = re.compile(
    r"\b(?:insert|update|delete|drop|create|alter|attach|detach|copy|export|import|pragma|install|load|call|set|reset|"
    r"truncate|vacuum|checkpoint|read_\w+|glob|parquet_\w+|duckdb_\w+|pg_\w+|sniff_csv|summarize|describe|show|use|begin|commit)\b",
    re.I,
)


class SqlRejected(ValueError):
    pass


def check_sql(sql: str) -> str:
    s = sql.strip().rstrip(";").strip()
    if not s:
        raise SqlRejected("empty query")
    if ";" in s:
        raise SqlRejected("only a single statement is allowed")
    if "--" in s or "/*" in s:
        raise SqlRejected("comments are not allowed")
    if not re.match(r"(?is)^(select|with)\b", s):
        raise SqlRejected("only SELECT queries are allowed")
    m = FORBIDDEN_SQL.search(s)
    if m:
        raise SqlRejected(f"forbidden keyword: {m.group(0).lower()}")
    if re.search(r"'[^']*(?:/|\\|\.parquet|\.csv|\.json|https?:)[^']*'", s, re.I):
        raise SqlRejected("file or URL literals are not allowed")
    ctes = {c.lower() for c in re.findall(r"(?is)\b(\w+)\s+as\s*\(", s)}
    for t in re.findall(r"(?is)\b(?:from|join)\s+([\w\".]+)", s):
        name = t.strip('"').lower()
        if name not in ALLOWED_TABLES and name not in ctes:
            raise SqlRejected(f"table not allowed: {name}")
    return s
