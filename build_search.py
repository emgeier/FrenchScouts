"""Build docs/search-index.json for docs/search.html from the cleaned text.

Uses data/clean/<ark>.txt (no page numbers available yet, so text is split into
~1500-character excerpts). Issues dated 1925-1929 are excluded from search.
If data/pages/<ark>.json exists (from fetch_pages.py), real page numbers are used.

Usage: python build_search.py
"""
from __future__ import annotations
import csv
import json
import re

import config

PAGES_DIR = config.DATA / "pages"
OUT = config.ROOT / "docs" / "search-index.json"
EXCLUDE_YEARS = range(1925, 1930)   # 1925-1929 not displayed
CHUNK = 1500


def chunk(text: str, size: int = CHUNK) -> list[str]:
    """Split on word boundaries into ~size-char excerpts."""
    words, out, cur, n = text.split(), [], [], 0
    for w in words:
        cur.append(w); n += len(w) + 1
        if n >= size:
            out.append(" ".join(cur)); cur, n = [], 0
    if cur:
        out.append(" ".join(cur))
    return out


def main() -> None:
    # results.csv can be stale; the cleaned files are the source of truth.
    csv_rows = {}
    if config.RESULTS_CSV.exists():
        with open(config.RESULTS_CSV, encoding="utf-8") as f:
            csv_rows = {r["ark"]: r for r in csv.DictReader(f)}
    rows = [csv_rows.get(p.stem, {"ark": p.stem}) for p in sorted(config.CLEAN_DIR.glob("*.txt"))]
    issues, skipped = [], 0
    for r in rows:
        ark = r["ark"]
        meta_f = config.RAW_DIR / f"{ark}.meta.json"
        meta = json.loads(meta_f.read_text("utf-8")) if meta_f.exists() else {}
        date = meta.get("date") or r.get("date", "") or ""
        m = re.match(r"\d{4}", date or "")
        if m and int(m.group()) in EXCLUDE_YEARS:
            skipped += 1
            continue
        clean = config.CLEAN_DIR / f"{ark}.txt"
        if not clean.exists():
            continue
        pf = PAGES_DIR / f"{ark}.json"
        if pf.exists():
            data = json.loads(pf.read_text("utf-8"))
            pages = sorted([int(p), re.sub(r"\s+", " ", t).strip()]
                           for p, t in data["text"].items() if t.strip())
            kind = "page"
        else:
            text = re.sub(r"\s+", " ", clean.read_text("utf-8")).strip()
            pages = [[i + 1, c] for i, c in enumerate(chunk(text))]
            kind = "excerpt"
        issues.append({"ark": ark, "title": meta.get("title") or r.get("title") or ark,
                       "date": date, "kind": kind, "pages": pages})
    issues.sort(key=lambda i: (i["date"], i["ark"]))
    OUT.write_text(json.dumps(issues, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"Wrote {OUT} ({OUT.stat().st_size/1e6:.1f} MB): {len(issues)} issues, "
          f"{skipped} excluded (1925-1929).")


if __name__ == "__main__":
    main()
