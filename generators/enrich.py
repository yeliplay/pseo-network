"""Raw JSONL -> unified pages. Template-only synthesis from structured fields (no invented facts).
Anti-thin gate: a page needs >=MIN_FIELDS populated fields + a non-empty record table, else dropped+logged."""
import json, math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scrapers"))
from common import RAW, slug  # noqa: E402

MIN_FIELDS = 4
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def read(name):
    p = os.path.join(RAW, name)
    return [json.loads(l) for l in open(p)] if os.path.exists(p) else []

def ev_pages():
    out = []
    for r in read("osm_ev.jsonl"):
        ops = {}
        for s in r["stations"]: ops[s["operator"]] = ops.get(s["operator"], 0) + 1
        top = sorted(ops.items(), key=lambda kv: -kv[1])[:5]
        out.append({"niche": "ev-chargers", "slug": r["slug"],
            "title": f"EV Charging Stations in {r['city']}, {r['state']} ({len(r['stations'])} stations)",
            "intro": f"{len(r['stations'])} public EV charging stations mapped within {r['radius_m']//1000} km of {r['city']}, {r['state']} (OpenStreetMap). Largest networks: " + ", ".join(f"{k} ({v})" for k, v in top) + ".",
            "fields": {"Stations found": len(r["stations"]), "Networks": len(ops),
                       "Top network": top[0][0] if top else "", "Search radius (km)": r["radius_m"] // 1000,
                       "Center": f"{r['lat']}, {r['lon']}"},
            "table": [{"Station": s["name"], "Operator": s["operator"], "Fee": s["fee"] or "?", "Lat": s["lat"], "Lon": s["lon"]} for s in r["stations"][:100]],
            "source": "OpenStreetMap (ODbL)", "source_url": "https://www.openstreetmap.org/"})
    return out

def haversine(a, b, c, d):
    p = math.pi / 180
    h = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 3959 * 2 * math.asin(math.sqrt(h))

def place_pages():
    rows = read("census_places.jsonl")
    buckets = {}
    for r in rows: buckets.setdefault((round(r["lat"] * 2), round(r["lon"] * 2)), []).append(r)
    out = []
    for r in rows:
        cand = [q for k in [(round(r["lat"]*2)+di, round(r["lon"]*2)+dj) for di in (-1,0,1) for dj in (-1,0,1)]
                for q in buckets.get(k, []) if q is not r]
        near = sorted(cand, key=lambda q: haversine(r["lat"], r["lon"], q["lat"], q["lon"]))[:5]
        total = r["aland_sqmi"] + r["awater_sqmi"]
        out.append({"niche": "places", "slug": f"{slug(r['name'])}-{r['state'].lower()}",
            "title": f"{r['name']}, {r['state']}: Area, Location & Nearby Places",
            "intro": f"{r['name']}, {r['state']} covers {r['aland_sqmi']:.2f} sq mi of land "
                     f"({'%d%%' % round(100*r['awater_sqmi']/total) if total else '0%'} water) at {r['lat']:.4f}, {r['lon']:.4f}. "
                     f"Nearest incorporated places: " + ", ".join(q["name"] for q in near) + ".",
            "fields": {"Land area (sq mi)": round(r["aland_sqmi"], 2), "Water area (sq mi)": round(r["awater_sqmi"], 2),
                       "Latitude": round(r["lat"], 4), "Longitude": round(r["lon"], 4),
                       "Nearest place": f"{near[0]['name']} ({haversine(r['lat'], r['lon'], near[0]['lat'], near[0]['lon']):.1f} mi)" if near else ""},
            "table": [{"Place": q["name"], "State": q["state"], "Distance (mi)": round(haversine(r["lat"], r["lon"], q["lat"], q["lon"]), 1),
                       "Land (sq mi)": round(q["aland_sqmi"], 2)} for q in near],
            "source": "U.S. Census Bureau Gazetteer 2024", "source_url": "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/"})
    return out

def salary_pages():
    out = []
    for r in read("bls_oes.jsonl"):
        money = lambda v: f"${float(v):,.0f}" if str(v).replace(".","").isdigit() else str(v)
        out.append({"niche": "salary", "slug": f"salary-{slug(r['occupation'])}",
            "title": f"{r['occupation']} Salary (BLS OEWS): Mean {money(r['mean_wage'])}, Median {money(r['median_wage'])}",
            "intro": f"U.S. Bureau of Labor Statistics OEWS estimate for {r['occupation']}: mean annual wage {money(r['mean_wage'])}, median {money(r['median_wage'])}, employment {r['employment']}.",
            "fields": {"Mean wage": money(r["mean_wage"]), "Median wage": money(r["median_wage"]),
                       "10th percentile": money(r["p10"]), "25th": money(r["p25"]), "75th": money(r["p75"]),
                       "90th": money(r["p90"]), "Employment": r["employment"], "Occupation code": r["code"]},
            "table": [{"Percentile": p, "Annual wage": money(v)} for p, v in
                      [("10th", r["p10"]), ("25th", r["p25"]), ("Median", r["median_wage"]), ("Mean", r["mean_wage"]), ("75th", r["p75"]), ("90th", r["p90"])] if v],
            "source": "BLS OEWS", "source_url": "https://www.bls.gov/oes/"})
    return out

def validate(pages):
    keep, drop = [], []
    for p in pages:
        filled = sum(1 for v in p["fields"].values() if v not in ("", None))
        (keep if filled >= MIN_FIELDS and p["table"] else drop).append(p)
    return keep, drop

def main():
    pages = []
    for fn in (ev_pages, place_pages, salary_pages):
        try: pages += fn()
        except Exception as e: print(f"WARN {fn.__name__}: {e}")
    keep, drop = validate(pages)
    seen, dedup = set(), []
    for p in keep:
        k = (p["niche"], p["slug"])
        if k not in seen: seen.add(k); dedup.append(p)
    for p in drop: print(f"THIN-DROP {p['niche']}/{p['slug']}")
    os.makedirs(os.path.join(ROOT, "data", "enriched"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "enriched", "pages.jsonl"), "w") as f:
        for p in dedup: f.write(json.dumps(p, ensure_ascii=False) + "\n")
    site_data = os.path.join(ROOT, "site", "src", "data"); os.makedirs(site_data, exist_ok=True)
    json.dump(dedup, open(os.path.join(site_data, "pages.json"), "w"), ensure_ascii=False)
    from collections import Counter
    print("pages:", dict(Counter(p["niche"] for p in dedup)), "thin-dropped:", len(drop))

if __name__ == "__main__":
    main()
