"""Demand discovery: Google Autocomplete miner + Trends RSS + Reddit pain-points.

Zero-cost, polite (jittered delays, backoff). Every failure is soft: one dead
source never kills the run (runner counts consecutive failures for ALERT.md).
Reddit's public .json is often walled for unauthenticated clients — extractor
fails soft by design; autocomplete+trends carry discovery regardless.
"""
from __future__ import annotations

import json
import random
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

UA = "pseo-pipeline/0.1 (local autonomous discovery; respects robots)"
SUGGEST = "http://suggestqueries.google.com/complete/search?client=firefox&q={q}"
TRENDS_RSS = [("US", "https://trends.google.com/trending/rss?geo=US")]

INTENT_WEIGHTS = [  # ordered: first match wins
    (r"\bvs\.?\b|versus", "vs", 30),
    (r"alternative", "alternative_to", 28),
    (r"\bcost\b|how much|pricing|price", "pricing", 30),
    (r"integration", "integrations", 22),
    (r"^best\b|top\b", "best_for", 26),
    (r"\bfor\b", "for", 18),
    (r"salary|pay|wage", "salary", 20),
]
DEFAULT_DELAY = 0.4


def classify(phrase: str) -> tuple[str, int]:
    """Return (intent_pattern, commercial_score) for a discovered phrase."""
    p = phrase.lower()
    for pat, name, score in INTENT_WEIGHTS:
        if re.search(pat, p):
            return name, score
    return "informational", 5


def _get(url: str, timeout: int = 20, tries: int = 3) -> bytes:
    last: Exception | None = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # 429/503/timeout -> exponential backoff + jitter
            last = e
            time.sleep(min(30, 2 ** i * 2) + random.uniform(0, 1))
    raise last  # type: ignore[misc]


def polite(cfg: dict) -> None:
    time.sleep(cfg.get("rate_limit_seconds", DEFAULT_DELAY) + random.uniform(0, 0.4))


def autocomplete(cfg: dict, niche: dict, limit_queries: int | None = None) -> list[tuple[str, str, int]]:
    """Mine suggestqueries for seeds x modifiers (+ a-z wildcards). Returns (seed, phrase, rank)."""
    found: list[tuple[str, str, int]] = []
    queries: list[str] = []
    for seed in niche["seed_terms"]:
        for mod in niche.get("modifiers", []):
            queries.append(mod.format(seed=seed, occupation=seed))
        first_mod = (niche.get("modifiers") or ["best {seed} for "])[0]
        for ch in niche.get("wildcard_letters", ""):
            queries.append(first_mod.format(seed=seed, occupation=seed) + ch)
    if limit_queries:
        queries = queries[:limit_queries]

    def mine(q: str) -> list[tuple[str, str, int]]:
        polite(cfg)
        try:
            data = json.loads(_get(SUGGEST.format(q=urllib.parse.quote(q))))
            suggestions = data[1] if len(data) > 1 else []
        except Exception as e:
            print(f"  autocomplete fail {q!r}: {e}")
            return []
        return [(q, p.strip().lower(), rank) for rank, p in enumerate(suggestions)]

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=cfg.get("autocomplete_workers", 3)) as ex:
        for batch in ex.map(mine, queries):
            found.extend(batch)
    return found


def trends_rss(cfg: dict, niche: dict) -> list[tuple[str, str, int]]:
    """Daily-trending RSS titles filtered to niche seed words."""
    out: list[tuple[str, str, int]] = []
    seeds = [s.lower() for s in niche["seed_terms"]]
    for geo, url in TRENDS_RSS:
        polite(cfg)
        try:
            root = ET.fromstring(_get(url))
        except Exception as e:
            print(f"  trends fail {geo}: {e}"); continue
        for rank, item in enumerate(root.iter("item")):
            title = (item.findtext("title") or "").strip().lower()
            if title and any(any(w in title for w in s.split()) for s in seeds):
                out.append((geo, title, rank))
    return out


def _reddit_oauth_token() -> str | None:
    """Script-app password grant (env REDDIT_CLIENT_ID/SECRET/USERNAME/PASSWORD).
    Fully hands-off in cron; returns None when not configured."""
    import os
    cid, sec = os.environ.get("REDDIT_CLIENT_ID"), os.environ.get("REDDIT_CLIENT_SECRET")
    user, pw = os.environ.get("REDDIT_USERNAME"), os.environ.get("REDDIT_PASSWORD")
    if not all([cid, sec, user, pw]):
        return None
    body = urllib.parse.urlencode({"grant_type": "password", "username": user, "password": pw}).encode()
    req = urllib.request.Request("https://www.reddit.com/api/v1/access_token", data=body,
                                 headers={"User-Agent": UA})
    req.add_header("Authorization", "Basic " + __import__("base64").b64encode(f"{cid}:{sec}".encode()).decode())
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())["access_token"]


def reddit_pain_points(cfg: dict, niche: dict, limit: int = 50) -> list[tuple[str, str, int]]:
    """Subreddit pain-point titles: OAuth search.json when env creds exist (cron-safe),
    else public .json (usually walled unauthenticated). Fails soft per subreddit."""
    out: list[tuple[str, str, int]] = []
    pat = re.compile(r"alternative| vs\.? |how much|recommend|switching from", re.I)
    token = None
    try:
        token = _reddit_oauth_token()
    except Exception as e:
        print(f"  reddit oauth fail: {type(e).__name__} (falling back to public .json)")
    for sub in niche.get("subreddits", []):
        polite(cfg)
        try:
            if token:
                q = urllib.parse.quote(f"subreddit:{sub} (alternative OR vs OR pricing OR recommend)")
                req = urllib.request.Request(
                    f"https://oauth.reddit.com/search?q={q}&sort=top&t=year&limit={limit}",
                    headers={"User-Agent": UA, "Authorization": f"bearer {token}"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    posts = json.loads(r.read())["data"]["children"]
                titles = [(c["data"].get("title") or "") for c in posts]
            else:
                data = json.loads(_get(f"https://www.reddit.com/r/{sub}/top.json?limit={limit}&t=week"))
                titles = [(c["data"].get("title") or "") for c in data["data"]["children"]]
        except Exception as e:
            print(f"  reddit fail r/{sub}: {type(e).__name__} (walled/429 — skipping)")
            continue
        for rank, title in enumerate(t.strip() for t in titles):
            if title and pat.search(title):
                out.append((f"r/{sub}", title.lower(), rank))
    return out


def discover(con, cfg: dict, limit_queries: int | None = None) -> int:
    """Run all sources for every niche; dedupe + score into keywords. Returns new-row count."""
    new = 0
    for niche in cfg.get("niches", []):
        found = (autocomplete(cfg, niche, limit_queries)
                 + trends_rss(cfg, niche) + reddit_pain_points(cfg, niche))
        for seed, phrase, rank in found:
            if len(phrase) < 3:
                continue
            intent, _score = classify(phrase)
            cur = con.execute(
                "INSERT OR IGNORE INTO keywords(seed_term,discovered_phrase,intent_pattern,"
                "autocomplete_rank,status,discovered_at) VALUES(?,?,?,?, 'new', datetime('now'))",
                (seed, phrase, intent, rank))
            new += cur.rowcount
        con.commit()
        print(f"  niche {niche['name']}: {len(found)} phrases mined")
    return new
