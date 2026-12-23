"""Forward collection of news and macro series, stamped with when we first saw each item.

Publishers revise macro data and feeds drop old news, so what was knowable at a moment can
only be recorded at that moment. The first fetch of a source is marked `backfill`: its
`first_seen_at` says nothing about when the item became public. Feed text is untrusted data.
"""

from __future__ import annotations

import csv
import io
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree

MAX_BYTES = 5_000_000
_FRED = 'https://fred.stlouisfed.org/graph/fredgraph.csv?id='
SOURCES = [
    dict(name='fed-press', kind='rss', url='https://www.federalreserve.gov/feeds/press_all.xml'),
    dict(name='ecb-press', kind='rss', url='https://www.ecb.europa.eu/rss/press.html'),
    dict(name='coindesk', kind='rss', url='https://www.coindesk.com/arc/outboundfeeds/rss/'),
    dict(name='whitehouse', kind='rss', url='https://www.whitehouse.gov/news/feed/'),
    dict(name='bbc-world', kind='rss', url='https://feeds.bbci.co.uk/news/world/rss.xml'),
    dict(name='sec', kind='rss', url='https://www.sec.gov/news/pressreleases.rss'),
    dict(name='cftc', kind='rss', url='https://www.cftc.gov/RSS/RSSGP/rssgp.xml'),
    dict(name='boj', kind='rss', url='https://www.boj.or.jp/en/rss/whatsnew.xml'),
    dict(name='bbc-business', kind='rss', url='https://feeds.bbci.co.uk/news/business/rss.xml'),
    dict(name='cointelegraph', kind='rss', url='https://cointelegraph.com/rss'),
    dict(name='theblock', kind='rss', url='https://www.theblock.co/rss.xml'),
    dict(name='decrypt', kind='rss', url='https://decrypt.co/feed'),
    # policy rate, CPI, unemployment, 2y and 10y yields, broad dollar index
    *(dict(name=s, kind='fred', url=_FRED + s) for s in ('DFF', 'CPIAUCSL', 'UNRATE', 'DGS2', 'DGS10', 'DTWEXBGS')),
]


def parse_rss(content: bytes) -> list[dict]:
    if b'<!DOCTYPE' in content or b'<!ENTITY' in content:
        raise ValueError('feed with a document type is rejected')
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as exc:
        raise ValueError(f'invalid feed: {exc}') from exc
    items = []
    for node in root.iter('item'):
        text = {child.tag: (child.text or '').strip() for child in node}
        key = text.get('guid') or text.get('link')
        if not key or not text.get('title'):
            continue
        try:
            stamp = parsedate_to_datetime(text['pubDate']).astimezone(timezone.utc)
            published = stamp.isoformat().replace('+00:00', 'Z')
        except (KeyError, TypeError, ValueError):
            published = None
        items.append(dict(key=key, title=text['title'], url=text.get('link'), published=published))
    if not items:
        raise ValueError('feed holds no items')
    return items


def parse_fred(content: bytes) -> list[dict]:
    rows = csv.reader(io.StringIO(content.decode('utf-8')))
    header = next(rows, None)
    if not header or len(header) != 2 or header[0] != 'observation_date':
        raise ValueError('unexpected FRED response')
    items = []
    for day, value in rows:
        if value in ('', '.'):
            continue
        try:
            date.fromisoformat(day)
            Decimal(value)
        except (ValueError, InvalidOperation) as exc:
            raise ValueError(f'invalid FRED row {day!r}') from exc
        items.append(dict(key=day, value=value))
    return items


def fetch_url(url: str) -> bytes:
    # FRED resets connections from an unknown client name; the Fed refuses the library's default.
    headers = {} if url.startswith(_FRED) else {'User-Agent': 'auraquant-research'}
    with urlopen(Request(url, headers=headers), timeout=30) as response:
        content = response.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise ValueError('response too large')
    return content


def _read(journal: Path) -> list[dict]:
    return [json.loads(line) for line in journal.read_text(encoding='utf-8').splitlines()] if journal.exists() else []


def collect(sources: list[dict], journal: Path, fetch=fetch_url) -> tuple[int, list[str]]:
    """Append unseen items and changed values; return how many and which sources failed."""
    latest, known = {}, set()
    for row in _read(journal):
        latest[row['source'], row['key']] = row.get('value')
        known.add(row['source'])
    added, errors = 0, []
    journal.parent.mkdir(parents=True, exist_ok=True)
    health = journal.with_name('health.json')  # last successful fetch per source
    succeeded = json.loads(health.read_text()) if health.exists() else {}
    # Fetch together, so one hanging publisher does not delay the rest; write one by one.
    with ThreadPoolExecutor(8) as pool:
        pages = [pool.submit(fetch, source['url']) for source in sources]
    for source, page in zip(sources, pages):
        name = source['name']
        try:
            items = (parse_rss if source['kind'] == 'rss' else parse_fred)(page.result())
        except (OSError, ValueError) as exc:
            errors.append(f'{name}: {exc}')
            continue
        seen = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z')
        fresh = []
        for item in items:
            key = (name, item['key'])
            if key in latest and latest[key] == item.get('value'):
                continue
            latest[key] = item.get('value')
            fresh.append(dict(item, source=name, first_seen_at=seen, backfill=name not in known))
        with journal.open('a', encoding='utf-8') as stream:
            stream.writelines(json.dumps(row, ensure_ascii=False, sort_keys=True) + '\n' for row in fresh)
        added += len(fresh)
        succeeded[name] = seen
    health.write_text(json.dumps(succeeded, sort_keys=True))
    return added, errors


def add_parser(commands) -> None:
    parser = commands.add_parser('feeds', help='collect news and macro series with first-seen times')
    parser.add_argument('--journal', type=Path, default=Path.home() / '.local/share/auraquant/feeds/journal.jsonl')


def main(args) -> int:
    added, errors = collect(SOURCES, args.journal)
    sys.stdout.write(f'added {added}, failed {len(errors)} of {len(SOURCES)}\n')
    for error in errors:
        sys.stderr.write(f'{error}\n')
    return 2 if errors else 0
