"""Niche A: EV charging stations per metro from OpenStreetMap (Overpass, no key)."""
import json, os, urllib.parse
from common import fetch, slug, write_jsonl

# (city, state, lat, lon, radius_m) — seed metros; extend freely, output shape is stable.
CITIES = [
    ("San Francisco", "CA", 37.7749, -122.4194, 15000), ("Los Angeles", "CA", 34.0522, -118.2437, 25000),
    ("San Diego", "CA", 32.7157, -117.1611, 20000), ("Austin", "TX", 30.2672, -97.7431, 20000),
    ("Houston", "TX", 29.7604, -95.3698, 25000), ("Dallas", "TX", 32.7767, -96.7970, 25000),
    ("Miami", "FL", 25.7617, -80.1918, 20000), ("Orlando", "FL", 28.5383, -81.3792, 20000),
    ("New York", "NY", 40.7128, -74.0060, 20000), ("Chicago", "IL", 41.8781, -87.6298, 20000),
    ("Phoenix", "AZ", 33.4484, -112.0740, 25000), ("Denver", "CO", 39.7392, -104.9903, 20000),
    ("Seattle", "WA", 47.6062, -122.3321, 20000), ("Las Vegas", "NV", 36.1699, -115.1398, 20000),
]
ENDPOINTS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]

def fetch_city(city, lat, lon, radius):
    q = (f'[out:json][timeout:60];('
         f'node["amenity"="charging_station"](around:{radius},{lat},{lon});'
         f'way["amenity"="charging_station"](around:{radius},{lat},{lon}););out center 500;')
    body = urllib.parse.urlencode({"data": q}).encode()
    last = None
    for ep in ENDPOINTS:
        try:
            return json.loads(fetch(ep, data=body, timeout=90, tries=3))["elements"]
        except Exception as e:
            last = e
    raise last

def main():
    rows = []
    for city, st, lat, lon, radius in CITIES:
        try:
            els = fetch_city(city, lat, lon, radius)
        except Exception as e:  # one metro failing must not kill the run (dead-letter in ops/run.py)
            print(f"SKIP {city}: {e}"); continue
        stations = []
        for el in els:
            t = el.get("tags", {})
            clat, clon = el.get("lat", (el.get("center") or {}).get("lat")), el.get("lon", (el.get("center") or {}).get("lon"))
            if clat is None: continue
            stations.append({"name": t.get("name") or "Unnamed station",
                             "operator": t.get("operator") or "Unknown",
                             "network": t.get("network") or "", "fee": t.get("fee", ""),
                             "lat": round(clat, 5), "lon": round(clon, 5)})
        rows.append({"city": city, "state": st, "lat": lat, "lon": lon, "radius_m": radius,
                     "slug": f"ev-chargers-in-{slug(city)}-{st.lower()}", "stations": stations})
        print(f"{city}: {len(stations)} stations")
    write_jsonl("osm_ev.jsonl", rows)

if __name__ == "__main__":
    main()
