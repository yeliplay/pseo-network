"""24/7 runner: lock -> scrape (3 niches) -> enrich -> optional Astro build.
SQLite state: per-step attempts, exponential retry window, dead_letter after MAX_ATTEMPTS.
Cron calls this; it never prompts and always exits 0/1 with a heartbeat in health.json."""
import json, os, sqlite3, subprocess, sys, time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB, HEALTH, LOCK = (os.path.join(ROOT, p) for p in ("data/state.db", "ops/health.json", "ops/.run.lock"))
MAX_ATTEMPTS = 5
STEPS = [("scrape_osm", ["fetch_osm.py"], "scrapers"), ("scrape_census", ["fetch_census.py"], "scrapers"),
         ("scrape_bls", ["fetch_bls.py"], "scrapers"), ("enrich", ["enrich.py"], "generators"),
         ("git_publish", ["publish.py"], "ops")]  # commit+push generated data; Vercel auto-deploys

def db():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    c = sqlite3.connect(DB)
    c.execute("""CREATE TABLE IF NOT EXISTS runs(step TEXT PRIMARY KEY, status TEXT,
        attempts INT DEFAULT 0, next_retry TEXT, last_error TEXT, updated_at TEXT)""")
    return c

def run_step(c, name, cmd, cwd):
    row = c.execute("SELECT attempts FROM runs WHERE step=?", (name,)).fetchone()
    attempts = (row[0] if row else 0) + 1
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=1800)
        if r.returncode: raise RuntimeError((r.stderr or r.stdout)[-500:])
        c.execute("INSERT INTO runs VALUES(?,?,0,NULL,NULL,?) ON CONFLICT(step) DO UPDATE SET status='ok',attempts=0,next_retry=NULL,last_error=NULL,updated_at=excluded.updated_at",
                  (name, "ok", datetime.now(timezone.utc).isoformat())); c.commit()
        print(f"OK {name}"); return True
    except Exception as e:
        dead = attempts >= MAX_ATTEMPTS
        nxt = None if dead else datetime.now(timezone.utc).timestamp() + 60 * (2 ** attempts)
        c.execute("INSERT INTO runs VALUES(?,?,?, ?,?,?) ON CONFLICT(step) DO UPDATE SET status=?,attempts=?,next_retry=?,last_error=?,updated_at=excluded.updated_at",
                  (name, "dead_letter" if dead else "failed", attempts, nxt and datetime.fromtimestamp(nxt, timezone.utc).isoformat(),
                   str(e)[-500:], datetime.now(timezone.utc).isoformat(),
                   "dead_letter" if dead else "failed", attempts, nxt and datetime.fromtimestamp(nxt, timezone.utc).isoformat(), str(e)[-500:]))
        c.commit(); print(f"{'DEAD-LETTER' if dead else 'FAIL(retry next cycle)'} {name}: {e}", file=sys.stderr); return False

def main():
    if os.path.exists(LOCK) and time.time() - os.path.getmtime(LOCK) < 3600:
        print("already running (lock <1h)"); return 0
    open(LOCK, "w").write(str(time.time()))
    ok = True
    try:
        c = db()
        for name, files, cwd in STEPS:
            ok &= run_step(c, name, [sys.executable, files[0]], os.path.join(ROOT, cwd))
        if "--build" in sys.argv:
            ok &= run_step(c, "astro_build", ["npm", "run", "build"], os.path.join(ROOT, "site"))
        c.close()
    finally:
        json.dump({"ts": datetime.now(timezone.utc).isoformat(), "ok": bool(ok)},
                  open(HEALTH, "w"), indent=1)
        if os.path.exists(LOCK): os.remove(LOCK)
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
