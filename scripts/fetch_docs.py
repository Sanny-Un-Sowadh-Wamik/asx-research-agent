"""Fetch the Endeavour Group IR documents listed in the catalogue, politely.

Checks robots.txt of the page host first, identifies itself, waits 10 s between requests (Endeavour's Crawl-delay) and verifies SHA-256
against catalog.json. It never touches asx.com.au (its terms prohibit automated access). The PDFs are copyright Endeavour Group: they
are cached under data/ (git-ignored) for analysis and never redistributed.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from pathlib import Path

UA = "portfolio-asx-agent/0.1 (open-data portfolio project; honours robots.txt)"
PAGE = "https://www.endeavourgroup.com.au/investor-relations/reports"
OUT = Path("data/raw")


def get(url: str) -> bytes:
    req = urllib.request.Request(url.replace(" ", "%20"), headers={"User-Agent": UA})
    return urllib.request.urlopen(req, timeout=120).read()  # noqa: S310


def main() -> int:
    rp = urllib.robotparser.RobotFileParser("https://www.endeavourgroup.com.au/robots.txt")
    rp.read()
    if not rp.can_fetch(UA, PAGE):
        print("robots.txt disallows the reports page; stopping", file=sys.stderr)
        return 1
    catalog = json.loads(Path("src/asxagent/catalog.json").read_text())
    html = get(PAGE).decode("utf8", "replace")
    links = {urllib.parse.unquote(u.rsplit("/", 1)[-1]): u for u in re.findall(r'href="([^"]+\.pdf[^"]*)"', html)}
    OUT.mkdir(parents=True, exist_ok=True)
    for d in catalog:
        dest = OUT / d["file"]
        if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest() == d["sha256"]:
            print("ok (cached)", d["file"])
            continue
        url = d["source_url"]
        if url not in links.values():
            print("link no longer on the IR page:", d["doc_id"], file=sys.stderr)
            continue
        dest.write_bytes(get(url))
        got = hashlib.sha256(dest.read_bytes()).hexdigest()
        print(
            "downloaded" if got == d["sha256"] else "downloaded (hash differs from catalogue: file was updated)",
            d["file"],
        )
        time.sleep(10)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
