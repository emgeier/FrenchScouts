"""Discover issue links for the scouting journals via Gallica's SRU search.

Run this on your own machine (Gallica's Cloudflare blocks datacenter IPs):

    python discover.py                 # 1930-1940, merge into arks.txt + links.txt
    python discover.py --dry-run       # just print what would be added
    python discover.py --from-dir sru/ # parse SRU XML pages saved from a browser

Stops at the first 403 (never hammers). Safe to re-run: existing entries are kept.
"""
import argparse
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import subprocess
import urllib.parse

import config

SRU = "https://gallica.bnf.fr/services/engine/search/sru"
# (title, periodical ark) pairs taken from the Gallica "all issues" searches.
JOURNALS = [
    ("Le Scout : revue des Scouts de France", "cb32866082w"),
    ("Le Scout : revue des Scouts de France", "cb32866090h"),
]
PAGE = 50
BROWSER_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
ARK_RE = re.compile(r"ark:/12148/([A-Za-z0-9]+)")


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def search(session, title, cb, start):
    params = {
        "operation": "searchRetrieve",
        "version": "1.2",
        "collapsing": "disabled",
        "query": f'(dc.title all "{title}") and arkPress all "{cb}_date"',
        "startRecord": start,
        "maximumRecords": PAGE,
    }
    # curl, not requests: Cloudflare blocks Python's TLS fingerprint on Gallica.
    url = SRU + "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    p = subprocess.run(
        ["curl", "-sS", "-m", str(config.REQUEST_TIMEOUT), "-A", BROWSER_UA,
         "-w", "\n%{http_code}", url],
        capture_output=True, check=True)
    body, _, code = p.stdout.rpartition(b"\n")
    if code.strip() != b"200":
        sys.exit(f"HTTP {code.decode().strip()} from Gallica. Check VPN/IP, wait, and re-run.\n"
                 f"URL: {url}")
    return ET.fromstring(body)


def parse(root):
    """Return (total, [(ark, year)]) from an SRU response."""
    total, out = 0, []
    for el in root.iter():
        if local(el.tag) == "numberOfRecords":
            total = int(el.text or 0)
        elif local(el.tag) == "record":
            ark, year = None, None
            for sub in el.iter():
                t, txt = local(sub.tag), (sub.text or "").strip()
                if t == "identifier" and ark is None and (m := ARK_RE.search(txt)):
                    ark = m.group(1)
                elif t == "date" and year is None and (m := re.search(r"\d{4}", txt)):
                    year = int(m.group())
            if ark:
                out.append((ark, year))
    return total, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-year", type=int, default=1930)
    ap.add_argument("--to-year", type=int, default=1940)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--from-dir", help="parse SRU XML pages saved from a browser "
                    "instead of querying Gallica")
    a = ap.parse_args()

    s = None
    found = {}
    if a.from_dir:
        files = sorted(Path(a.from_dir).glob("*.xml"))
        if not files:
            sys.exit(f"no .xml files in {a.from_dir}")
        for f in files:
            try:
                total, recs = parse(ET.fromstring(f.read_bytes()))
            except ET.ParseError as e:
                sys.exit(f"{f.name}: not valid XML ({e}). Save the page source, not HTML.")
            print(f"{f.name}: {len(recs)} records (search total {total})")
            for ark, year in recs:
                found[ark] = year
    for title, cb in ([] if a.from_dir else JOURNALS):
        start, total = 1, None
        while total is None or start <= total:
            total, recs = parse(search(s, title, cb, start))
            print(f"{cb}: {start}-{start + PAGE - 1} of {total} ({len(recs)} parsed)")
            if not recs:
                break
            for ark, year in recs:
                found[ark] = year
            start += PAGE
            time.sleep(config.REQUEST_DELAY_SECONDS)

    wanted = {k: y for k, y in found.items()
              if y is None or a.from_year <= y <= a.to_year}
    undated = [k for k, y in wanted.items() if y is None]
    print(f"discovered {len(found)}; in {a.from_year}-{a.to_year}: {len(wanted)} "
          f"({len(undated)} without a date, kept)")

    arks_path = config.ARKS_FILE
    existing = [l.strip() for l in arks_path.read_text().splitlines()]
    have = {l for l in existing if l and not l.startswith("#")}
    new = sorted(k for k in wanted if k not in have)
    print(f"{len(new)} new arks")
    if a.dry_run or not new:
        return
    with arks_path.open("a") as f:
        f.write("".join(f"{k}\n" for k in new))
    with (config.ROOT / "links.txt").open("a") as f:
        f.write("".join(f"https://gallica.bnf.fr/ark:/12148/{k}\n" for k in new))
    print("appended to arks.txt and links.txt; now run: python fetch.py")


if __name__ == "__main__":
    main()
