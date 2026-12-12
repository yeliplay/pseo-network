# Programmatic SEO Network — Blueprint (Phase 3, awaiting approval)

## Stack ($0)
- Scraper/enricher: Python 3 stdlib first (`urllib`, `csv`, `json`, `sqlite3`) — no paid APIs, no deps until a site proves JS-rendering is needed, then local Playwright.
- State: SQLite (`data/state.db`) — `sources, rows(page_key, payload_json, status, attempts, next_retry_at, last_error), builds, deploys, dead_letter`.
- Site: Astro static (`getStaticPaths` from JSON, `@astrojs/sitemap`, JSON-LD per template). Output = plain HTML.
- Deploy: `git push` → GitHub (connected) → Vercel auto-deploy (connected). No Cloudflare needed.
- Runner: system cron in WSL/Windows Task Scheduler calling one entrypoint, file-locked. No scheduler framework.
- Alerts/indexing: Gmail + Google Search Console via Composio — **agent-in-loop only** (see Risks).

## Layout
```
scrapers/    fetch_<source>.py        # raw -> data/raw/<source>.jsonl (append-only)
data/        raw/  enriched/*.jsonl  state.db
generators/  enrich.py  validate.py  # dedupe, drop rows missing key facts (anti-thin gate)
site/        astro src/pages/[slug].astro, templates, sitemap
ops/         run.py (lock, retry, dead-letter)  cron.sh  health.json
```

## Pipeline (per niche)
1. Scrape public dataset → raw JSONL with source URL + fetched_at.
2. Enrich: template-only synthesis from structured fields (no free-form AI facts). Gate: page must have ≥N unique data points + unique aggregation/table vs siblings, else skip (logged).
3. Generate: one slug/row, internal links to hub + sibling pages, JSON-LD, sitemap auto.
4. Build → git commit/push → Vercel. Record deploy URL/status in SQLite.
5. Agent session (periodic, not cron): submit sitemap via Composio GSC, spot-check indexing, Gmail alert only on dead-letter/build failure.

## Self-healing loop (`ops/run.py`)
- File lock (skip if already running). Per-row `attempts`, exponential backoff + jitter, `next_retry_at`.
- 403/429/block: backoff, UA/rate-limit, mark source degraded; after 5 fails → `dead_letter`, continue rest of pipeline.
- Build failure: keep last good deploy live (Vercel rollback = don't push), log, retry next cycle.
- Heartbeat `ops/health.json` each run; stale >2× interval = alert on next agent check.

## Candidate first niches (pick one — needs a public structured dataset + search demand)
A. EV chargers / amenities by city (OpenStreetMap Overpass, free) — `[amenity] in [city]`
B. Jobs salary by city/role (BLS OEWS public tables) — `salary for [job] in [city]`
C. ZIP/city demographics & housing (Census API, free key) — `[place] demographics`
Recommend A: no key, no ToS issues, rich unique per-page data (count, list, map coords).

## Risks
- Composio MCP cannot be called by unattended cron. Cron does scrape→build→push only; GSC/Gmail steps run in a Claude session (or later add Composio SDK/API key to cron). $0 hands-off indexing is therefore periodic-agent, not pure cron.
- WSL machine must stay on with cron running; Windows sleep kills it.
- `composio` skill: Snyk CRITICAL (Gen/Socket clean, manual grep clean). `playwright-cli`: Snyk HIGH. Review before trusting beyond read-only use.
