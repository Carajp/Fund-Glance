#!/usr/bin/env python3
import json
import re
import sys
import urllib.request
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parents[2]
INDEX = ROOT / 'index.html'

USER_AGENT = 'Mozilla/5.0 (compatible; Fund-Glance/1.0)'


def fetch(isin):
    urls = [
        f'https://investment.fidelity.co.uk/funds/factsheet/{isin}',
        f'https://professionals.fidelity.co.uk/funds/factsheet/{isin}',
    ]
    last_error = None
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as response:
                html = response.read().decode('utf-8', errors='replace')

            # Try the compact text pattern used on Fidelity factsheet pages.
            text = re.sub(r'<[^>]+>', ' ', html)
            text = re.sub(r'\s+', ' ', text)
            m = re.search(
                r'Price\s*\(GBP\)\s*£?\s*([0-9]+(?:\.[0-9]+)?)'
                r'.{0,500}?([+-]?[0-9]+(?:\.[0-9]+)?)\s*%'
                r'.{0,500}?(\d{2}/\d{2}/\d{4})',
                text,
                re.I,
            )
            if not m:
                raise ValueError('Could not find price/change/date on factsheet')

            return {
                'price': float(m.group(1)),
                'change': float(m.group(2)),
                'date': m.group(3),
                'url': url,
            }
        except Exception as exc:
            last_error = exc

    raise RuntimeError(f'{isin}: {last_error}')


def main():
    if not INDEX.exists():
        raise SystemExit(f'Cannot find {INDEX}')

    source = INDEX.read_text(encoding='utf-8')

    # Discover ISINs already present in index.html. This keeps the updater tied
    # to the funds the app itself knows about rather than maintaining two lists.
    isins = list(dict.fromkeys(re.findall(r'\b(?:GB|IE|LU)[A-Z0-9]{10}\b', source)))
    if not isins:
        raise SystemExit('No ISINs found in index.html')

    results = {}
    for isin in isins:
        try:
            results[isin] = fetch(isin)
            r = results[isin]
            print(f"{isin}: {r['price']} {r['change']:+.2f}% {r['date']}")
        except Exception as exc:
            print(f'WARNING: {exc}', file=sys.stderr)

    if not results:
        raise SystemExit('No fund prices could be updated')

    # The existing app is expected to contain each ISIN near its fallback
    # values. Replace a nearby price/date/change conservatively where possible.
    updated = source
    changed = False
    for isin, r in results.items():
        pos = updated.find(isin)
        if pos < 0:
            continue
        start = max(0, pos - 800)
        end = min(len(updated), pos + 1600)
        chunk = updated[start:end]
        original = chunk

        # Common object-property forms used by Fund Glance.
        chunk = re.sub(r"(price\s*:\s*)[0-9]+(?:\.[0-9]+)?", rf"\g<1>{r['price']}", chunk, count=1)
        chunk = re.sub(r"(change\s*:\s*)[+-]?[0-9]+(?:\.[0-9]+)?", rf"\g<1>{r['change']}", chunk, count=1)
        chunk = re.sub(r"(date\s*:\s*['\"])[^'\"]+(['\"])", rf"\g<1>{r['date']}\2", chunk, count=1)

        if chunk != original:
            updated = updated[:start] + chunk + updated[end:]
            changed = True

    if not changed:
        # Still fail loudly: a green Action that writes nothing would hide a
        # mismatch between this updater and index.html's current structure.
        raise SystemExit('Prices were fetched, but index.html did not match the expected fallback fields')

    INDEX.write_text(updated, encoding='utf-8')
    print(f'Updated {len(results)} fund(s) at {datetime.now().isoformat(timespec="seconds")}')


if __name__ == '__main__':
    main()
