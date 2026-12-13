"""24/7 orchestrator: python -m pipeline.runner --mode [discover|scrape|matrix|all] [--demo]

Lockfile-protected (stale >1h ignored). Every run ends with a health summary.
Critical failures (>=3 consecutive scraper failures or an exception) write
ALERT.md + run_logs — Composio MCP is agent-in-loop only and cannot be invoked
from unattended cron, so ALERT.md is the reliable unattended channel; an agent
session can relay it via Composio Gmail/GSC on its next check.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
import traceback

from .build_matrix import build
from .config import ROOT, load_config
from .db import counts, connect, log
from .discover_demand import discover
from .scrape_entities import scrape

LOCK = os.path.join(ROOT, "pipeline", ".runner.lock")
ALERT = os.path.join(ROOT, "ALERT.md")


def _acquire_lock() -> bool:
    if os.path.exists(LOCK) and time.time() - os.path.getmtime(LOCK) < 3600:
        return False
    with open(LOCK, "w") as f:
        f.write(str(int(time.time())))
    return True


def _release_lock() -> None:
    if os.path.exists(LOCK):
        os.remove(LOCK)


def _alert(con, job: str, message: str) -> None:
    log(con, job, "critical", 0, message)
    with open(ALERT, "w") as f:
        f.write(f"# CRITICAL: {job}\n\n{message}\n\n"
                f"Logged to run_logs. Relay via Composio Gmail on next agent check.\n")
    print(f"ALERT written: {ALERT}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", choices=["discover", "scrape", "matrix", "all"], default="all")
    ap.add_argument("--demo", action="store_true",
                    help="dry-run caps: ~few autocomplete queries, ~10 entities per source")
    args = ap.parse_args(argv)
    if not _acquire_lock():
        print("runner already active (lock <1h) — skipping"); return 0

    con = connect()
    failures = 0
    try:
        cfg = load_config()
        if args.mode in ("discover", "all"):
            print("== discover ==")
            n = discover(con, cfg, limit_queries=6 if args.demo else None)
            log(con, "discover", "ok", n)
            print(f"new keywords: {n}")
        if args.mode in ("scrape", "all"):
            print("== scrape ==")
            stored, failures = scrape(con, cfg, limit=10 if args.demo else None)
            log(con, "scrape", "ok" if failures == 0 else "partial", stored)
            print(f"entities stored: {stored}, source failures: {failures}")
        if args.mode in ("matrix", "all"):
            print("== matrix ==")
            n = build(con, cfg)
            log(con, "matrix", "ok", n)
            print(f"matrix rows queued: {n}")
        if failures >= 3:
            _alert(con, "scrape", f"{failures} consecutive source failures (>=3 threshold)")
        summary = counts(con)
        print("HEALTH:", summary)
        log(con, "runner", "ok", summary["matrix_ready"])
        return 1 if failures >= 3 else 0
    except Exception as e:
        traceback.print_exc()
        _alert(con, "runner", f"{type(e).__name__}: {e}")
        return 1
    finally:
        con.close()
        _release_lock()


if __name__ == "__main__":
    sys.exit(main())
