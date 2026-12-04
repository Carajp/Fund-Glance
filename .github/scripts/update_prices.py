#!/usr/bin/env python3
import html
import re
import sys
import urllib.request
from pathlib import Path

ISINS = [
    'GB00BJS8SJ34',
    'GB00B76WP695',
    'GB00B849DT80',
    'GB00B59G4Q73',
    'GB00BMJJJF91',
    'IE00B76VTL96',
]

INDEX = Path('index.html')
USER_AGENT = 'Mozilla/5.0 (compatible; Fund-Glance/1.0; +https://<scrubbed-url-domain>/Carajp/Fund-Glance)'

def fetch(isin):
        urls = [
        f'https://investment.fidelity.co.uk/funds/factsheet/{isin}',
        f'https://professionals.fidelity.co.uk/funds/factsheet/{isin}',
    ]
    last_error = None
    for url in urls:
        try:
            request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept-Language': 'en-GB,en;q=0.9'})
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read().decode('utf-8', errors='replace')
            text = html.unescape(re.sub(r'<[^>]+>', ' ', raw))
            text = re.sub(r'\s+', ' ', text)
            price_match = re.search(r'Price\s*\(GBP\)\s*£\s*([0-9,]+(?:\.[0-9]+)?)', text, re.I)
            date_match = re.search(r'Price\s*\(GBP\).*?([0-3]?\d/[01]?\d/20\d{2})', text, re.I)
            change_match = re.search(r'Price\s*\(GBP\)\s*£\s*[0-9,.]+\s*([+-]?[0-9.]+)%', text, re.I)
            if not price_match or not date_match:
                raise ValueError('price or date not found in factsheet')
            day, month, year = date_match.group(1).split('/')
            return {
                'price': float(price_match.group(1).replace(',', '')),
                'date': f'{year}-{int(month):02d}-{int(day):02d}',
                'change': float(change_match.group(1)) if change_match else 0.0,
            }
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f'{isin}: {last_error}')

def replace_entry(source, isin, quote):
    pattern = re.compile(
        rf"('{re.escape(isin)}':\{{price:)[0-9.]+(,date:')[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}(',changePct:)[+-]?[0-9.]+(,source:')[^']+('\}})")
    replacement = (rf"\g<1>{quote['price']:.4f}\g<2>{quote['date']}"
                   rf"\g<3>{quote['change']:.2f}\g<4>Fidelity\g<5>")
    updated, count = pattern.subn(replacement, source, count=1)
    if count != 1:
        raise RuntimeError(f'{isin}: fallback entry not found')
    return updated

def main():
    source = INDEX.read_text(encoding='utf-8')
    successes = 0
    errors = []
    for isin in ISINS:
        try:
            quote = fetch(isin)
            source = replace_entry(source, isin, quote)
            print(f"{isin}: {quote['price']:.4f} on {quote['date']}")
            successes += 1
        except Exception as exc:
            errors.append(str(exc))
            print(f'WARNING: {exc}', file=sys.stderr)
    if successes == 0:
        raise SystemExit('No fund prices could be updated')
    INDEX.write_text(source, encoding='utf-8')
    if errors:
        print(f'Updated {successes}/{len(ISINS)} funds; unchanged: {len(errors)}')

if __name__ == '__main__':
    main()
