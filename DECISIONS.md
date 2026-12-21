# Decisions

## ADR-001: Do not retrieve ASX announcements
**Context.** The brief's natural source is the ASX announcements platform. The brief also says: if automated access is not permitted, report it and stop. ASX's Terms of Use (read 2026-12-22) prohibit spiders, screen scrapers and similar tools for monitoring, downloading or copying site content without written consent, and allow only personal non-commercial saving via a browser. robots.txt is more permissive than the terms.
**Decision.** No automated access to asx.com.au or its announcement PDFs, and no use of undocumented API endpoints. The owner may supply announcement PDFs manually; the catalogue accepts any local PDF by adding an entry.
**Consequence.** No price-sensitive announcement feed, no announcement dates beyond what the documents state.

## ADR-002: Use the company's own investor-relations documents
**Context.** The results releases, trading updates and annual report that matter for a drinks retailer are also published on the company's IR page. Endeavour's robots.txt allows crawling (10 s delay) and its site terms have no automated-access clause. Woolworths' robots.txt disallows everything. The CDN hosting the PDFs has no robots file.
**Decision.** One company (Endeavour), eight documents, fetched at 10 s intervals with an identifying User-Agent, cached locally, never redistributed. Chosen so every label could be checked by eye.
**Consequence.** Narrow scope; extending needs a fresh terms check per host.

## ADR-003: No LLM in the evaluated system
**Context.** No model key was available and I will not ask for one in chat.
**Decision.** A deterministic `RulePolicy` plans and an extractor with a metric catalogue reads. `LLMPolicy` implements the same interface for a real model (JSON action protocol, untrusted-text instruction) and is tested with a scripted client only.
**Consequence.** The evaluation measures the harness, not an LLM. Any claim about LLM agent quality would be invented, so none is made.

## ADR-004: Own loop, not an agent framework
Six moving parts (policy, five tools, budgets, trace) fit in ~150 lines and every behaviour is covered by a test; a framework would add dependencies without removing code. Revisit if branching plans or parallel tool calls are needed.

## ADR-005: Cite-or-omit is enforced in the tool layer
`write_note` re-checks each fact against the fetched, sanitised text (quote on the cited page, value inside the quote) regardless of who proposed it. A compromised or sloppy policy cannot put an unsupported number in a note. Facts whose quote contains advice language are dropped; a note that still contains recommendation language is withheld.

## ADR-006: Evaluation design and its limits
51 facts over 20 tasks were typed from the PDFs, each with page and quote; `eval/make_tasks.py` fails if a quote is not on its page. Metrics: fact recall, fact precision (on labelled keys), citation validity (independent re-check), wrong-or-unsupported share, tasks fully correct. Task wording was adjusted before the first run where a label asked for more than the question did (five edits, all before any agent run). The first run found two extractor bugs (U+02BC apostrophe is a *letter* to regex `\w`; a 700-character lookahead was too short); `results/eval_first_run.json` keeps the pre-fix numbers. Because patterns, labels and fixes all came from the same eight documents, the result is a development-set result.

## ADR-007: Injection defence is layered, and what is not defended
(1) Control flow never depends on document text (rule policy); (2) documents are loadable only by catalogue id; (3) a sanitiser removes sentences that look like instructions to a model (override phrases, role markers, tool names, exfiltration, destructive SQL), with a false-positive scan over every real page; (4) SQL is SELECT-only over allow-listed tables with external access disabled and configuration locked; (5) notes are advice-filtered. Not defended: a planted *false figure* written as an ordinary sentence (data poisoning), and a note title chosen by a compromised policy.

## ADR-008: Replay
Each run writes a JSONL trace with full observations. `replay` feeds recorded observations to a fresh policy and raises `ReplayDivergence` if the policy asks for a different action, so a code change that alters behaviour on a recorded run is caught.

## ADR-009: PDF text quirks
Bullet glyphs arrive as private-use characters (`U+E000..F8FF`), sometimes glued to numbers ("install \ue0a31,900"); they are stripped. The apostrophe in "Dan Murphy's" is `U+02BC`, a letter-class character, so patterns use `\S{0,2}` rather than `\W`.

## ADR-010: Licence tool
P01 gold Parquet is materialised into in-memory DuckDB tables, then `enable_external_access=false` and `lock_configuration=true`. Queries are wrapped in a row limit and interrupted after a timeout.

## ADR-011: Apple-style interface
**Decision.** The dashboard (and the P03 and P05 web UIs) use an Apple-style system: SF system font stack, grouped grey background with white cards and hairlines, a segmented control for pages, a translucent sticky toolbar for filters (solid when the user asks for reduced transparency), tabular numerals, 28 px controls on desktop and 44 px on touch, 2 px focus rings, reduced-motion support, and light/dark from the system setting with no in-app switch. The brand colour is kept to the title mark and the main data series rather than a header band.
**Verification.** Chart colours are CSS variables (no hard-coded hex in `app.js`, tested); every series and text colour is tested for WCAG contrast against the card colour in both appearances (3:1 for graphics, 4.5:1 for text). Not verified: VoiceOver, increased-contrast mode, and real touch devices. The Apple HIG reference pages were not available in this session, so this follows the design skill's summary rules, not the pages themselves.

