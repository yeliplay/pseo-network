"""Commit generated data (if changed) and push — Vercel auto-deploys on push.
Only generated artifacts are committed; source edits stay manual."""
import os, subprocess, sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ["site/src/data/pages.json", "data/enriched/pages.jsonl"]

def git(*args, timeout=180):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    if r.returncode: raise RuntimeError((r.stderr or r.stdout)[-400:])
    return r.stdout.strip()

def main():
    git("add", "--", *FILES)
    changed = git("status", "--porcelain", "--", *FILES)
    if not changed:
        print("git_publish: no data changes"); return 0
    branch = git("rev-parse", "--abbrev-ref", "HEAD") or "master"
    msg = f"data refresh {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ')}"
    git("commit", "-m", msg + "\n\nCo-Authored-By: Claude Code <noreply@anthropic.com>")
    git("push", "origin", branch, timeout=300)
    print(f"git_publish: committed + pushed to {branch} ({msg})")
    return 0

if __name__ == "__main__":
    sys.exit(main())
