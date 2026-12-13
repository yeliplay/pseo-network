"""Combinatorial matrix: entities x validated keywords -> page blueprints.

Pattern 1: [A] vs [B]          same-category pairs, both density-complete
Pattern 2: Best [cat] for [x]  autocomplete 'best_for' phrases x category entities
Pattern 3: [Entity] cost/specs entities with >=5 fields + pricing/salary keyword or price-ish fields
Uniqueness: page_matrix.slug UNIQUE + INSERT OR IGNORE (no near-duplicate permutations).
"""
from __future__ import annotations

import itertools

from .config import load_config
from .db import log, slugify
from .discover_demand import INTENT_WEIGHTS

PRICEISH = ("price", "pricing", "cost", "salary", "wage", "mean", "median", "fee", "rate")


def _score_density(points: int) -> int:
    return min(30, points * 3)


def _queue(con, cfg, slug, page_type, a_id, b_id, keyword, score) -> int:
    status = "ready" if score >= cfg.get("min_quality_score", 20) else "low_quality"
    cur = con.execute(
        "INSERT OR IGNORE INTO page_matrix(slug,page_type,primary_entity_id,secondary_entity_id,"
        "target_keyword,quality_score,status,generated_at) VALUES(?,?,?,?,?,?,?,datetime('now'))",
        (slug, page_type, a_id, b_id, keyword, score, status))
    return cur.rowcount


def build(con, cfg: dict) -> int:
    """Build all patterns; returns rows newly queued."""
    new = 0
    entities = con.execute("SELECT * FROM entities").fetchall()
    by_cat: dict[str, list] = {}
    for e in entities:
        by_cat.setdefault(e["category"], []).append(e)
    keywords = con.execute(
        "SELECT * FROM keywords WHERE intent_pattern IN ('vs','best_for','pricing','salary','for')"
    ).fetchall()

    # Pattern 1: vs pairs (top entities per category, capped)
    cap = cfg.get("max_vs_pairs_per_category", 105)
    for cat, ents in by_cat.items():
        top = sorted(ents, key=lambda e: -e["data_point_count"])[:15]
        pairs = list(itertools.combinations(top, 2))[:cap]
        for a, b in pairs:
            score = 30 + _score_density(min(a["data_point_count"], b["data_point_count"])) - 10
            new += _queue(con, cfg, slugify(f"{a['name']} vs {b['name']}"), "vs",
                          a["id"], b["id"], f"{a['name']} vs {b['name']}", score)

    # Pattern 2: Best [category] for [use-case] from validated keywords
    for kw in keywords:
        phrase = kw["discovered_phrase"]
        if kw["intent_pattern"] != "best_for" or " for " not in phrase:
            continue
        usecase = phrase.rsplit(" for ", 1)[-1]
        for cat, ents in by_cat.items():
            if not any(tok in phrase for tok in cat.split("_")) and cat not in phrase:
                continue
            for e in sorted(ents, key=lambda x: -x["data_point_count"])[:20]:
                score = 26 + _score_density(e["data_point_count"]) - 10
                new += _queue(con, cfg, slugify(f"best {cat} for {usecase}"),
                              "best_for", e["id"], None, phrase, score)

    # Pattern 3: entity cost & specs (price-ish fields)
    for e in entities:
        raw = (e["raw_json"] or "").lower()
        if not any(p in raw for p in PRICEISH):
            continue
        kw_hit = any(e["name"].lower() in k["discovered_phrase"] for k in keywords)
        score = 30 + _score_density(e["data_point_count"]) - (0 if kw_hit else 12)
        new += _queue(con, cfg, slugify(f"{e['name']} cost and specs"), "cost_specs",
                      e["id"], None, f"{e['name']} cost", score)
    con.commit()
    # mark consumed keywords as used
    con.execute("UPDATE keywords SET status='used' WHERE status='new' AND intent_pattern IN"
                " ('vs','best_for','pricing','salary','for')")
    con.commit()
    log(con, "build_matrix", "ok", new)
    return new
