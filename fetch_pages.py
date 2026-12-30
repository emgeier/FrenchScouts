"""Fetch per-page OCR text so the search page can report true page numbers.

The cached data/raw/<ark>.txt drops blank pages, so its page numbers are not
reliable. This writes data/pages/<ark>.json = {"pages": N, "text": {"1": "...", ...}}
with the real Gallica page (vue) number as key. Resumable: finished arks are skipped,
and a partially-fetched ark resumes from data/pages/<ark>.partial.json.

Usage: python fetch_pages.py [--limit N]
"""
from __future__ import annotations
import json
import sys
import time

import requests

import config
from fetch import read_arks, get_page_count, _get, _alto_page_text

PAGES_DIR = config.DATA / "pages"
PAGES_DIR.mkdir(parents=True, exist_ok=True)


def fetch_pages_for(ark: str, session: requests.Session) -> bool:
    out = PAGES_DIR / f"{ark}.json"
    part = PAGES_DIR / f"{ark}.partial.json"
    if out.exists():
        return True
    n = get_page_count(ark, session)
    time.sleep(config.REQUEST_DELAY_SECONDS)
    if n == 0:
        print(f"  {ark}: no page count, skipping")
        return False
    text: dict[str, str] = json.loads(part.read_text("utf-8")) if part.exists() else {}
    for p in range(1, n + 1):
        if str(p) in text:
            continue
        resp = _get(session, config.ALTO_URL.format(ark=ark, page=p))
        if resp is not None and resp.status_code == 200:
            resp.encoding = resp.apparent_encoding or "utf-8"
            text[str(p)] = _alto_page_text(resp.text)
        elif resp is not None and resp.status_code == 404:
            text[str(p)] = ""
        else:
            print(f"  {ark} p{p}: failed; will retry on next run")
            part.write_text(json.dumps(text, ensure_ascii=False), "utf-8")
            return False
        time.sleep(config.REQUEST_DELAY_SECONDS)
    out.write_text(json.dumps({"pages": n, "text": text}, ensure_ascii=False), "utf-8")
    part.unlink(missing_ok=True)
    print(f"  {ark}: {n} pages saved")
    return True


def main() -> None:
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
    arks = read_arks()
    session = requests.Session()
    session.headers.update({"User-Agent": config.USER_AGENT})
    todo = [a for a in arks if not (PAGES_DIR / f"{a}.json").exists()]
    if limit:
        todo = todo[:limit]
    print(f"{len(todo)} of {len(arks)} documents still need per-page text.")
    ok = 0
    for i, ark in enumerate(todo, 1):
        print(f"[{i}/{len(todo)}] {ark}")
        ok += fetch_pages_for(ark, session)
    print(f"Done: {ok}/{len(todo)} fetched.")


if __name__ == "__main__":
    main()
