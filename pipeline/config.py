"""Load pipeline/config.yaml (single source of knobs)."""
from __future__ import annotations

import os

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_config(path: str | None = None) -> dict:
    path = path or os.path.join(os.path.dirname(__file__), "config.yaml")
    with open(path) as f:
        cfg = yaml.safe_load(f)
    cfg.setdefault("rate_limit_seconds", 0.4)
    cfg.setdefault("min_data_points", 5)
    cfg.setdefault("min_quality_score", 20)
    cfg.setdefault("max_vs_pairs_per_category", 105)
    return cfg
