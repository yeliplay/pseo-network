"""Niche C: US places from Census Gazetteer (no key; ACS API now requires one).
Includes land/water area + centroid; enrich.py derives nearest places (unique per page)."""
import io, os, zipfile
from common import fetch, write_jsonl

URL = os.environ.get("GAZETTEER_URL",
    "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_place_national.zip")
# Seed states (FIPS): CA TX FL NY IL AZ NV WA CO ID — extend freely.
STATES = set(os.environ.get("PSEO_STATES", "06,48,12,36,17,04,32,53,08,16").split(","))
STATE_ABBR = {"01":"AL","02":"AK","04":"AZ","05":"AR","06":"CA","08":"CO","09":"CT","10":"DE","11":"DC","12":"FL",
 "13":"GA","15":"HI","16":"ID","17":"IL","18":"IN","19":"IA","20":"KS","21":"KY","22":"LA","23":"ME","24":"MD",
 "25":"MA","26":"MI","27":"MN","28":"MS","29":"MO","30":"MT","31":"NE","32":"NV","33":"NH","34":"NJ","35":"NM",
 "36":"NY","37":"NC","38":"ND","39":"OH","40":"OK","41":"OR","42":"PA","44":"RI","45":"SC","46":"SD","47":"TN",
 "48":"TX","49":"UT","50":"VT","51":"VA","53":"WA","54":"WV","55":"WI","56":"WY"}

def main():
    raw = fetch(URL, timeout=120)
    z = zipfile.ZipFile(io.BytesIO(raw))
    name = [n for n in z.namelist() if n.endswith(".txt")][0]
    lines = z.read(name).decode("utf-8", "ignore").splitlines()
    hdr = [h.strip() for h in lines[0].split("\t")]  # 2024 file is tab-delimited
    rows = []
    for ln in lines[1:]:
        c = {k: v.strip() for k, v in zip(hdr, ln.split("\t"))}
        geoid = c.get("GEOID", "")
        if geoid[:2] not in STATES: continue
        try:
            rows.append({"geoid": geoid, "name": c["NAME"].replace(" city", "").replace(" town", ""),
                         "state": STATE_ABBR.get(geoid[:2], geoid[:2]),
                         "aland_sqmi": float(c["ALAND_SQMI"]), "awater_sqmi": float(c["AWATER_SQMI"]),
                         "lat": float(c["INTPTLAT"]), "lon": float(c["INTPTLONG"])})
        except (KeyError, ValueError): continue
    write_jsonl("census_places.jsonl", rows)

if __name__ == "__main__":
    main()
