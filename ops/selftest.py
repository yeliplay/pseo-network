"""Self-check: anti-thin gate drops sparse pages, keeps rich ones. Run: python3 ops/selftest.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "generators"))
from enrich import validate  # noqa: E402

thin = {"niche": "x", "slug": "thin", "fields": {"A": 1}, "table": [{"a": 1}]}
rich = {"niche": "x", "slug": "rich", "fields": {str(i): i for i in range(6)}, "table": [{"a": 1}]}
keep, drop = validate([thin, rich])
assert [p["slug"] for p in keep] == ["rich"] and [p["slug"] for p in drop] == ["thin"], (keep, drop)
print("selftest OK")
