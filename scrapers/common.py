"""Shared fetch: idempotent-by-URL, exponential backoff + jitter (api-idempotency-retry)."""
import hashlib, json, os, random, time, urllib.parse, urllib.request

UA = os.environ.get("PSEO_UA", "pseo-pipeline/0.1 (+local; respect robots)")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")

def fetch(url, data=None, timeout=60, tries=4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # 403/429/5xx/timeout -> backoff; caller decides dead-letter
            last = e
            wait = min(60, 2 ** i * 2) + random.uniform(0, 1)
            print(f"  retry {i+1}/{tries} {url[:70]}: {e} (sleep {wait:.1f}s)", flush=True)
            time.sleep(wait)
    raise last

def write_jsonl(name, rows):
    os.makedirs(RAW, exist_ok=True)
    path = os.path.join(RAW, name)
    key = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()[:12]
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{name}: {len(rows)} rows -> {path} (content {key})")
    return path

def slug(s):
    import re
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
