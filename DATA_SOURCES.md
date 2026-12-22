# Data sources

| Source | Used? | Access checked (2026-12-22) | Notes |
|---|---|---|---|
| ASX announcements platform / asx.com.au | **No** | robots.txt allows most paths, but the [Terms of Use](https://www.asx.com.au/content/asx/home/legals/terms-of-use.html) prohibit "any spider, screen scraper, robot, other similar software or device ... to use or access the Site in any way whatsoever, including monitoring, downloading or copying any content" without ASX's prior written consent | Not retrieved; undocumented ASX/Markit API endpoints were not used either |
| Endeavour Group investor relations: https://www.endeavourgroup.com.au/investor-relations/reports | **Yes** (8 PDFs) | robots.txt: empty `Disallow`, `Crawl-delay: 10`; site Terms & Conditions page has no automated-access clause (only a copyright notice) | Files are served from `cdn.prod.website-files.com`, which returns an AccessDenied error for `/robots.txt` (no robots file exists); they are linked directly from the permitted IR page. Fetched at 10 s intervals with an identifying User-Agent |
| Woolworths Group investor pages | No | robots.txt `Disallow: /` | Respected |
| Coles Group, Treasury Wine Estates investor pages | No | robots.txt permits; pages reachable | Out of scope for this build (one company so every label could be checked by hand); no terms were reviewed in full |
| P01 liquor-licence lakehouse (gold tables) | Yes, optional | local | Victorian licence register via Liquor Control Victoria / Victorian Gambling and Casino Control Commission data; see the P01 repo for licence and caveats |
| Share prices, analyst data | No | not sourced | No free source with clear terms was verified |

## Documents (cached in `data/raw/`, git-ignored, SHA-256 in `src/asxagent/catalog.json`)

F26 full-year profit and dividend announcement; F26 full-year investor presentation (cached, used as a fallback document); 2026 annual report; F26 half-year profit announcement; F26 half-year investor presentation (fallback); F26 first-quarter trading update; F27 AGM (Q1) trading update; 2026 Investor Day presentation. Copyright Endeavour Group Limited. Used for analysis only; short quotations (with page numbers) appear in `results/` and `eval/tasks.json`.

## Unseen test documents (retrieved 2026-12-22, cached in `data/unseen/`, git-ignored)

Four Endeavour Group releases linked from https://www.endeavourgroup.com.au/archive/results-and-presentations-archive,
fetched 10 s apart with an identifying User-Agent after checking robots.txt: F25 full-year and half-year profit
announcements, F25 first-quarter and third-quarter trading updates (the third-quarter one is not used by the test, as the
agent has no third-quarter slot). Copyright Endeavour Group Limited; short quotations appear in `eval/unseen.py`.
