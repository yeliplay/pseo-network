# Programmatic SEO Network ($0, hands-off)

Pipeline: `scrapers/` → `data/raw/` → `generators/enrich.py` (anti-thin gate) → Astro `site/` → GitHub → Vercel.
Runner: `ops/run.py` (SQLite `data/state.db`: attempts, backoff window, dead-letter after 5). Heartbeat: `ops/health.json`.

## Run
```bash
python3 ops/selftest.py          # gate check
python3 ops/run.py               # scrape all niches + enrich + auto-commit/push data (Vercel deploys on push)
python3 ops/run.py --build       # + local astro build into site/dist (verification only; Vercel builds remotely)
bash ops/cron.sh                 # cron entrypoint (crontab: 17 */6 * * * ... ops/cron.sh)
```

## Niches
- **ev-chargers** — OpenStreetMap/Overpass, 14 seed metros in `scrapers/fetch_osm.py`.
- **places** — Census Gazetteer 2024 (tab-delimited), states in `$PSEO_STATES` (default CA,TX,FL,NY,IL,AZ,NV,WA,CO,ID). Census ACS API now requires a key, hence Gazetteer + computed nearest places.
- **salary** — BLS OEWS `oes_nat.xlsx`, stdlib parser in `scrapers/fetch_bls.py`. ⚠️ bls.gov Akamai-blocks this machine (403/checkpoint HTML): download the xlsx in a browser to `data/raw/oes_nat.xlsx` (`$OEWS_URL` override works too), re-run. Nothing is fabricated if missing; the step dead-letters in SQLite.

## Deploy (Vercel, $0)
Repo root = `site/` settings: build `npm run build`, output `dist`. Set `SITE_URL` env to the real domain (sitemap/absolute URLs).
`site/src/data/pages.json` is committed generated data — `ops/publish.py` (run as the `git_publish` step) auto-commits + pushes it after each enrich, so cron refreshes deploy hands-off. Source-code edits still need a manual commit.

## Composio (agent-in-loop, not cron)
GitHub/Gmail/Vercel connected. GSC + Sheets: see PLAN.md auth links (regenerate if expired).
Cron cannot call Composio MCP; sitemap submission (`GOOGLE_SEARCH_CONSOLE_SUBMIT_SITEMAP`) and Gmail alerts run in a Claude session.
