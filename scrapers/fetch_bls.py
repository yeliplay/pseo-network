"""Niche B: BLS OEWS national wages. Stdlib xlsx parser (zip+XML), no openpyxl.

Source: $OEWS_URL or https://www.bls.gov/oes/2023/may/oes_nat.xlsx
NOTE: bls.gov returned Akamai 403 from the build machine. If blocked, download
oes_nat.xlsx in a browser into data/raw/ and re-run — parser uses the local file
first. No wage data is ever fabricated.
"""
import os, zipfile, xml.etree.ElementTree as ET
from common import RAW, fetch, write_jsonl

URL = os.environ.get("OEWS_URL", "https://www.bls.gov/oes/2023/may/oes_nat.xlsx")
LOCAL = os.path.join(RAW, "oes_nat.xlsx")
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}

def col_idx(ref):  # "AB12" -> 27
    s = "".join(ch for ch in ref if ch.isalpha()); n = 0
    for ch in s: n = n * 26 + (ord(ch) - 64)
    return n - 1

def parse_xlsx(path):
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        root = ET.fromstring(z.read("xl/sharedStrings.xml"))
        shared = ["".join(t.text or "" for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")) for si in root]
    sheet = sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))[0]
    rows = []
    for row in ET.fromstring(z.read(sheet)).iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row"):
        cells = {}
        for c in row.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}c"):
            v = c.find("m:v", NS); t = c.find("m:is/m:t", NS)
            val = (t.text if t is not None else v.text) if (v is not None or t is not None) else ""
            if c.get("t") == "s" and val != "": val = shared[int(val)]
            cells[col_idx(c.get("r", "A1"))] = val
        rows.append([cells.get(i, "") for i in range(max(cells, default=-1) + 1)])
    return rows

def main():
    if os.path.exists(LOCAL) and open(LOCAL, "rb").read(2) != b"PK":
        print("dropping non-xlsx placeholder at", LOCAL); os.remove(LOCAL)
    if not os.path.exists(LOCAL):
        os.makedirs(RAW, exist_ok=True)
        blob = fetch(URL, timeout=180)
        if blob[:2] != b"PK":  # Akamai checkpoint HTML served with 200 — never save as data
            raise SystemExit(f"BLS blocked (non-xlsx response, {len(blob)} bytes). "
                             "Download oes_nat.xlsx in a browser -> data/raw/oes_nat.xlsx, then re-run.")
        with open(LOCAL, "wb") as f: f.write(blob)
    rows = parse_xlsx(LOCAL)
    hi = next((i for i, r in enumerate(rows)
               if any("OCC_TITLE" in str(c) for c in r) or any(c.strip() == "Occupation" for c in r)), None)
    if hi is None: raise SystemExit("OEWS header row not found — format changed?")
    hdr = [str(c).strip() for c in rows[hi]]
    out = []
    for r in rows[hi + 1:]:
        d = dict(zip(hdr, r + [""] * (len(hdr) - len(r))))
        title = d.get("OCC_TITLE") or d.get("Occupation") or ""
        if not title or title.startswith("*"): continue
        pick = lambda *ks: next((d[k] for k in ks if d.get(k) not in (None, "")), "")
        out.append({"occupation": title, "code": pick("OCC_CODE", "Code"),
                    "mean_wage": pick("A_MEAN", "Mean Wage"), "median_wage": pick("A_MEDIAN", "Median Wage"),
                    "p10": pick("A_PCT10"), "p25": pick("A_PCT25"), "p75": pick("A_PCT75"), "p90": pick("A_PCT90"),
                    "employment": pick("TOT_EMP", "Employment")})
    write_jsonl("bls_oes.jsonl", [o for o in out if o["mean_wage"]])

if __name__ == "__main__":
    main()
