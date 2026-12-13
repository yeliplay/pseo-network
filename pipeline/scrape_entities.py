"""Structured supply: pluggable factual-entity adapters + Data Density Gate.

Adapters: local_jsonl (workspace datasets), json_api (httpx), html_table
(httpx+BeautifulSoup tables / JSON-LD). JS-heavy pages would need the
Playwright/Crawl4AI fallback seam (adapter type 'browser', intentionally not
installed — heavy; add when a JSON/HTML source proves insufficient).
Polite: jittered delays, backoff on 429/503, UA rotation. Checkpointing is
SQLite itself: entities upsert by (category, slug), re-runs resume naturally.
"""
from __future__ import annotations

import json
import os
import random
import re
import time

import httpx

from .config import ROOT
from .db import log, slugify

UAS = [
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Safari/17.4",
]


def _polite(cfg: dict) -> None:
    time.sleep(cfg.get("rate_limit_seconds", 0.4) + random.uniform(0, 0.5))


def _fetch_text(cfg: dict, url: str, timeout: int = 30) -> str:
    """urllib + descriptive UA — Wikimedia/servers that 403 httpx fingerprints accept this."""
    import urllib.request
    last = None
    for i in range(4):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "pseo-pipeline/0.1 (local factual-data collection; contact: site owner)"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            last = e
            time.sleep(min(30, 2 ** i * 2) + random.uniform(0, 1))
    raise last  # type: ignore[misc]


def _fetch(cfg: dict, url: str, timeout: int = 30) -> httpx.Response:
    last = None
    for i in range(4):
        try:
            r = httpx.get(url, headers={"User-Agent": random.choice(UAS)}, timeout=timeout,
                          follow_redirects=True)
            if r.status_code in (429, 503) and i < 3:
                time.sleep(min(60, 2 ** i * 3) + random.uniform(0, 2)); continue
            r.raise_for_status()
            return r
        except Exception as e:
            last = e
            time.sleep(min(30, 2 ** i * 2) + random.uniform(0, 1))
    raise last  # type: ignore[misc]


def _nested(obj: dict, dotted: str):
    cur = obj
    for part in dotted.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def count_data_points(raw: dict) -> int:
    """Distinct non-null factual attributes (price/features/ratings/specs/...)."""
    return sum(1 for v in raw.values() if v not in (None, "", [], {}))


def _put(con, cfg, category: str, name: str, raw: dict, source_url: str) -> bool:
    """Density gate + upsert. Returns True if stored."""
    if not name or count_data_points(raw) < cfg.get("min_data_points", 5):
        return False
    con.execute(
        "INSERT INTO entities(category,name,slug,source_url,raw_json,data_point_count,updated_at)"
        " VALUES(?,?,?,?,?,?,datetime('now')) ON CONFLICT(category,slug) DO UPDATE SET"
        " name=excluded.name, source_url=excluded.source_url, raw_json=excluded.raw_json,"
        " data_point_count=excluded.data_point_count, updated_at=datetime('now')",
        (category, str(name), slugify(str(name)), source_url,
         json.dumps(raw, default=str), count_data_points(raw)))
    return True


def adapter_local_jsonl(con, cfg, src: dict, limit: int | None) -> int:
    path = os.path.join(ROOT, src["path"])
    if not os.path.exists(path):
        print(f"  skip missing {src['path']}"); return 0
    n = 0
    for line in open(path):
        row = json.loads(line)
        name = row.get(src.get("name_field", "name"))
        if _put(con, cfg, src["category"], name or "", row, src["path"]):
            n += 1
        if limit and n >= limit:
            break
        _polite(cfg)
    con.commit()
    return n


def adapter_json_api(con, cfg, src: dict, limit: int | None) -> int:
    _polite(cfg)
    data = _fetch(cfg, src["url"]).json()
    if isinstance(data, list) and len(data) >= 2 and isinstance(data[1], list) and "total" in data[0]:
        items = data[1]  # World Bank [meta, rows] shape
    elif isinstance(data, list):
        items = data
    else:
        items = data.get("results") or data.get("data") or []
    n = 0
    for row in items:
        if limit and n >= limit:
            break
        name = _nested(row, src.get("name_field", "name")) or row.get("name", "")
        if _put(con, cfg, src["category"], str(name), row, src["url"]):
            n += 1
        _polite(cfg)
    con.commit()
    return n


def adapter_html_table(con, cfg, src: dict, limit: int | None) -> int:
    """Parse first Wikipedia-style table (or JSON-LD items) into fact records."""
    from bs4 import BeautifulSoup

    _polite(cfg)
    soup = BeautifulSoup(_fetch_text(cfg, src["url"]), "html.parser")
    records: list[dict] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            payload = json.loads(script.string or "")
            records += payload if isinstance(payload, list) else [payload]
        except Exception:
            pass
    if not records:
        table = soup.find("table", class_="wikitable") or soup.find("table")
        if table:
            headers = [th.get_text(" ", strip=True) for th in table.find_all("th")][:14]
            for tr in table.find_all("tr")[1:]:
                cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
                if cells:
                    records.append(dict(zip(headers, cells)))
    n = 0
    for row in records:
        if limit and n >= limit:
            break
        name = row.get("Country") or row.get("name") or row.get("Name") or next(iter(row.values()), "")
        if _put(con, cfg, src["category"], str(name), row, src["url"]):
            n += 1
        _polite(cfg)
    con.commit()
    return n


def adapter_github(con, cfg, src: dict, limit: int | None) -> int:
    """GitHub topic search (unauthenticated, 10 req/min): factual repo fields as entity data."""
    import urllib.parse
    q = urllib.parse.quote(f"topic:{src['topic']} stars:>{src.get('min_stars', 50)}")
    url = f"https://api.github.com/search/repositories?q={q}&sort=stars&per_page=30"
    _polite(cfg)
    data = json.loads(_fetch_text(cfg, url))
    n = 0
    for repo in data.get("items", []):
        if limit and n >= limit:
            break
        raw = {"full_name": repo["full_name"], "description": repo.get("description"),
               "stars": repo["stargazers_count"], "forks": repo["forks_count"],
               "watchers": repo["watchers_count"], "language": repo.get("language"),
               "license": (repo.get("license") or {}).get("spdx_id"),
               "topics": repo.get("topics"), "open_issues": repo["open_issues_count"],
               "homepage": repo.get("homepage"), "created_at": repo["created_at"],
               "updated_at": repo["updated_at"], "url": repo["html_url"]}
        if _put(con, cfg, src["category"], repo["full_name"], raw, repo["html_url"]):
            n += 1
        _polite(cfg)
    con.commit()
    return n


ADAPTERS = {"local_jsonl": adapter_local_jsonl, "json_api": adapter_json_api,
            "html_table": adapter_html_table, "github": adapter_github}


def scrape(con, cfg: dict, limit: int | None = None) -> tuple[int, int]:
    """Run every configured source. Returns (stored, failures)."""
    stored = failures = 0
    for src in cfg.get("entity_sources", []):
        fn = ADAPTERS.get(src.get("type", ""))
        if not fn:
            print(f"  unknown adapter {src.get('type')} — skipped"); failures += 1; continue
        lim = limit or src.get("limit")
        try:
            n = fn(con, cfg, src, lim)
            stored += n
            print(f"  {src['type']} {src.get('category')}: {n} entities (density-gated) -> sqlite")
        except Exception as e:
            failures += 1
            log(con, f"scrape:{src.get('category')}", "error", 0, str(e))
            print(f"  FAILED {src.get('type')}/{src.get('category')}: {e}")
    return stored, failures
