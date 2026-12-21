# P05 plan (written before building)

## Feasibility and what is allowed (the brief's milestone 1)
- **ASX announcements platform: not used.** ASX's website terms (https://www.asx.com.au/content/asx/home/legals/terms-of-use.html, read 2026-12-22) prohibit
  using "any spider, screen scraper, robot, other similar software or device ... to use or access the Site in any way whatsoever, including monitoring,
  downloading or copying any content" without ASX's prior written consent, and restrict reuse to personal, non-commercial purposes. ASX's robots.txt allows
  most paths, but the terms govern, so no automated retrieval from asx.com.au or its announcement PDFs was attempted.
- **Company investor-relations pages: used, narrowly.** Endeavour Group (ticker EDV; Australia's largest drinks retailer, Dan Murphy's and BWS): robots.txt
  `Disallow:` empty with `Crawl-delay: 10`, terms page has no automated-access clause. Documents are the company's own results releases and trading updates hosted on
  its IR page. They are © Endeavour Group, so PDFs are cached locally only (git-ignored), quoted in short spans, and never redistributed.
- **Not used:** Woolworths Group (robots.txt `Disallow: /`). Coles and Treasury Wine Estates pages allow access but expose mostly annual reports and no comparable
  results releases through plain HTML; scope was kept to one company so every labelled fact could be verified by eye.
- **Price data:** none. The project works without it and no free, permitted source was verified.
- **No investment advice.** The agent reports sourced facts. Advice language is blocked by a filter, tested, and every note carries a disclaimer.
- **No LLM was available**, so the default policy and extractor are deterministic (rule-based) behind the same interfaces an LLM would use; an Anthropic adapter
  is unit-tested with a mock and not evaluated. All reported numbers are for the deterministic agent.

## Architecture
Planner/executor loop (plain Python state machine; a framework is not justified for a six-tool loop) with tools: `search_announcements(ticker, since)`,
`fetch_document(url)` (PDF to text with page refs), `extract_facts(doc, schema)` (value + unit + quote + page), `query_licences(sql)` (read-only SELECT over P01 gold,
allow-listed tables, row limit, timeout), `write_note(sections)`. Budgets: steps, tokens (counted from text volume for the deterministic model), wall clock.
Every run writes a JSONL trace (step, tool, args, result summary, tokens, cost, hash); a trace replays deterministically to the same note.

## Guardrails
Read-only tools; SQL allow-list; prompt-injection defence (fetched text is data; instruction-like lines are stripped and flagged, never executed; tool arguments are
validated against the task, not the document); cite-or-omit (a fact needs document, page and a quote that actually appears on that page); advice-language filter.

## Evaluation (labels written before running the agent)
20 company-period tasks over verified documents with hand-labelled expected facts; metrics: fact recall and precision, citation validity, hallucination rate,
tool-call success, steps per task, cost and latency, injection pass rate over 5 planted documents. Baseline: single-shot over the concatenated, context-limited text of all
documents (the way a long-context call would see them). Report honestly, including losses.

## Test strategy
Unit tests for PDF parsing, quote verification, SQL guard, injection sanitiser, budget enforcement, trace replay determinism, advice filter, and an end-to-end run on
synthetic documents; the evaluation harness runs in CI on the synthetic fixtures.
