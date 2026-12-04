#!/usr/bin/env python3
"""Fetch the latest public fund prices and save them to prices.json.

Source: the Financial Times fund tearsheets (markets.ft.com), looked up by ISIN.
The page (index.html) reads prices.json, so nothing in index.html is rewritten.
A fund that can't be fetched keeps its previous price.
"""
import html
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INDEX = ROOT / "index.html"
OUT = ROOT / "prices.json"
FT = "https://markets.ft.com/data/funds/tearsheet/summary?s={isin}:{ccy}"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


def get_text(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-GB"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read().decode("utf-8", "replace")
    # Strip the markup down to plain text: sturdier than relying on exact HTML.
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", raw, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(text))


def fetch_ft(isin):
    last_err = None
    for ccy in ("GBP", "GBX"):
        try:
            text = get_text(FT.format(isin=isin, ccy=ccy))
        except Exception as exc:
            last_err = exc
            continue
        m = re.search(r"Price \((GBP|GBX)\)\s*([\d,]+(?:\.\d+)?)", text)
        if not m:
            last_err = ValueError(f"no price on FT page ({ccy})")
            continue
        price = float(m.group(2).replace(",", ""))
        if m.group(1) == "GBX":
            price /= 100                      # pence -> pounds
        change = None
        c = re.search(r"Today's Change\s*-?[\d,.]+\s*/\s*(-?[\d.]+)%", text)
        if c:
            change = float(c.group(1))
        date = None
        d = re.search(r"as of ([A-Z][a-z]{2} \d{1,2} \d{4})", text)
        if d:
            date = datetime.strptime(d.group(1), "%b %d %Y").date().isoformat()
        return {"price": price, "date": date, "changePct": change,
                "currency": "GBP", "source": "FT"}
    raise last_err or ValueError("not found")


def main():
    page = INDEX.read_text(encoding="utf-8")
    isins = list(dict.fromkeys(re.findall(r"\b(?:GB|IE)[0-9A-Z]{9}[0-9]\b", page)))
    print(f"Found {len(isins)} ISIN(s): {', '.join(isins)}")

    try:
        old = json.loads(OUT.read_text(encoding="utf-8"))
    except Exception:
        old = {}

    prices, got = {}, 0
    for isin in isins:
        try:
            p = fetch_ft(isin)
            prev = (old.get(isin) or {}).get("price")
            if prev and not (0.7 < p["price"] / prev < 1.3):
                raise ValueError(f"{p['price']} is implausibly far from previous {prev}; ignored")
            if not p["date"]:
                p["date"] = datetime.now(timezone.utc).date().isoformat()
            prices[isin] = p
            got += 1
            print(f"{isin}: £{p['price']} @ {p['date']} ({p['changePct']}%)")
        except Exception as exc:
            print(f"{isin}: ERROR: {exc}", file=sys.stderr)
            if isin in old:
                prices[isin] = old[isin]          # keep last known price

    if not got:
        raise SystemExit("No fund prices could be fetched")

    prices["_updated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    OUT.write_text(json.dumps(prices, indent=2) + "\n", encoding="utf-8")
    print(f"Fetched {got}/{len(isins)}; wrote {OUT.name}")


if __name__ == "__main__":
    main()
