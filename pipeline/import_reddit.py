"""Import Composio Reddit search results into keywords (used by the scheduled agent task).

Usage: python3 -m pipeline.import_reddit <results.json>
Input: JSON list of {"title": str, "subreddit": str} (or {"posts": [...]} from Composio).
Pain-point regex filters junk; classify() scores intent; INSERT OR IGNORE dedupes.
"""
from __future__ import annotations

import json
import re
import sys

from .db import connect, log
from .discover_demand import classify

PAIN = re.compile(r"alternative|vs\.?|how much|pricing|price|cost|switch|recommend|worth|pay|salary|negotiat|cheaper|budget", re.I)
NICHE = re.compile(r"crm|salesforce|hubspot|sales|saas|salary|job|software|marketing", re.I)


def main(path: str) -> int:
    data = json.load(open(path))
    posts = data["posts"] if isinstance(data, dict) else data
    con, new = connect(), 0
    for rank, p in enumerate(posts):
        title = (p.get("title") or "").strip()
        if not title or not (NICHE.search(title) and PAIN.search(title)):
            continue
        intent, _ = classify(title)
        cur = con.execute(
            "INSERT OR IGNORE INTO keywords(seed_term,discovered_phrase,intent_pattern,"
            "autocomplete_rank,status,discovered_at) VALUES(?,?,?,?, 'new', datetime('now'))",
            (f"r/{p.get('subreddit', 'reddit')}", title.lower(), intent, rank))
        new += cur.rowcount
    con.commit()
    log(con, "reddit_composio_discover", "ok", new)
    print(f"imported {new} new pain-point keywords ({len(posts)} posts scanned)")
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "/dev/stdin"))
