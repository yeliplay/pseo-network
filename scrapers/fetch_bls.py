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
    """Stream sheet1 (510MB XML / ~1.6M all-areas rows) row-by-row; keep only rows matching
    OEWS_AREA_TYPES (default national) once the header is known. Never materializes the sheet."""
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for _, si in ET.iterparse(z.open("xl/sharedStrings.xml"), events=("end",)):
            if si.tag.endswith("}si"):
                shared.append("".join(t.text or "" for t in si.iter() if t.tag.endswith("}t"))); si.clear()
    sheet = "xl/worksheets/sheet1.xml"
    want = {v.strip().lower() for v in os.environ.get("OEWS_AREA_TYPES", "National,U.S. Total").split(",")}
    hdr, rows = None, []
    for _, row in ET.iterparse(z.open(sheet), events=("end",)):
        if not row.tag.endswith("}row"): continue
        cells = {}
        for c in row:
            if not c.tag.endswith("}c"): continue
            v = t = None
            for ch in c:
                if ch.tag.endswith("}v"): v = ch.text
                if ch.tag.endswith("}is"): t = "".join(x.text or "" for x in ch.iter() if x.tag.endswith("}t"))
            val = t if t is not None else (v or "")
            if c.get("t") == "s" and val != "": val = shared[int(val)]
            cells[col_idx(c.get("r", "A1"))] = val
        row.clear()
        vals = [cells.get(i, "") for i in range(max(cells, default=-1) + 1)]
        if hdr is None:
            if any("OCC_TITLE" in str(x) for x in vals) or any(str(x).strip() == "Occupation" for x in vals):
                hdr = [str(x).strip() for x in vals]
                print("header:", hdr)
            continue
        d = dict(zip(hdr, vals + [""] * (len(hdr) - len(vals))))
        area = str(d.get("AREA_TYPE") or d.get("AREA") or "").strip()
        if area.lower() in want or area == "1":  # OEWS area_type 1 = national
            rows.append(vals)
    return [hdr] + rows if hdr else rows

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
        if str(d.get("NAICS", "")).strip() not in ("000000", "0", ""): continue  # cross-industry slice only
        out.append({"occupation": title, "code": pick("OCC_CODE", "Code"),
                    "mean_wage": pick("A_MEAN", "Mean Wage"), "median_wage": pick("A_MEDIAN", "Median Wage"),
                    "p10": pick("A_PCT10"), "p25": pick("A_PCT25"), "p75": pick("A_PCT75"), "p90": pick("A_PCT90"),
                    "employment": pick("TOT_EMP", "Employment")})
    write_jsonl("bls_oes.jsonl", [o for o in out if o["mean_wage"]])

if __name__ == "__main__":
    main()
