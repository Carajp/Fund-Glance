#!/usr/bin/env python3
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE = "https://fundology.uk/api/funds"
INDEX = Path(__file__).resolve().parents[2] / "index.html"


def fetch(isin):
    req = urllib.request.Request(
        f"{BASE}/{isin}",
        headers={"User-Agent": "Fund-Glance/1.0", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)

    latest = data.get("latest") or {}
    price = latest.get("nav")
    date = latest.get("date")
    currency = latest.get("currency")
    if price is None or not date:
        raise ValueError(f"No latest price/date returned for {isin}")
    return float(price), date, currency


def main():
    text = INDEX.read_text(encoding="utf-8")
    isins = list(dict.fromkeys(re.findall(r"GB[0-9A-Z]{10}", text)))
    if not isins:
        raise RuntimeError("No UK ISINs found in index.html")

    print(f"Found {len(isins)} ISIN(s)")
    results = {}
    for isin in isins:
        try:
            price, date, currency = fetch(isin)
            results[isin] = {"price": price, "date": date, "currency": currency}
            print(f"{isin}: {price} {currency or ''} @ {date}")
        except Exception as exc:
            print(f"{isin}: ERROR: {exc}", file=sys.stderr)

    if not results:
        raise RuntimeError("No fund prices could be fetched")

    # Update simple fund objects in index.html where an ISIN and fallback price/date
    # occur in the same object. Existing formatting is preserved as far as possible.
    changed = 0
    for isin, latest in results.items():
        obj_re = re.compile(r"(\{[^{}]*?" + re.escape(isin) + r"[^{}]*?\})", re.S)
        m = obj_re.search(text)
        if not m:
            print(f"{isin}: no matching simple object in index.html; leaving unchanged", file=sys.stderr)
            continue
        old = m.group(1)
        new = re.sub(r"(price\s*:\s*)[0-9]+(?:\.[0-9]+)?", lambda z: z.group(1) + str(latest["price"]), old, count=1)
        new = re.sub(r"(date\s*:\s*['\"])[^'\"]+(['\"])", lambda z: z.group(1) + latest["date"] + z.group(2), new, count=1)
        if new != old:
            text = text[:m.start()] + new + text[m.end():]
            changed += 1

    if changed:
        INDEX.write_text(text, encoding="utf-8")
    print(f"Changed {changed} fund object(s)")


if __name__ == "__main__":
    main()
