"""Today's premium of dated futures over the coin, and a note when it becomes large. Information only.

Same arithmetic as the rule in dated.py, which failed its test: the yield shown assumes holding to delivery
with enough margin. Prices are the previous UTC day's closes from Binance's public daily archive.
"""
from __future__ import annotations

import calendar
import csv
import io
import json
import subprocess
import zipfile
from datetime import date, datetime
from pathlib import Path

from .dated import COIN, DAY, EDGE, MIN_DAYS, MIN_VOLUME, ROUND_TRIP, daily_rates, net_yield, rate_on

SYMBOLS = ('BTCUSDT', 'ETHUSDT')
ARCHIVE = 'https://data.binance.vision/data'


def deliveries(day: date, count: int = 3) -> list[date]:
    """The next quarterly delivery days: the last Friday of March, June, September and December."""
    found, year, month = [], day.year, (day.month + 2) // 3 * 3
    while len(found) < count:
        last = date(year, month, calendar.monthrange(year, month)[1])
        friday = last - (last.weekday() - 4) % 7 * DAY
        if friday > day:
            found.append(friday)
        year, month = (year + 1, 3) if month == 12 else (year, month + 3)
    return found


def download(url: str, tries: int = 6) -> bytes | None:
    """File content, or None when the archive answers that it has no such file. The network here comes and goes."""
    for _ in range(tries):
        done = subprocess.run(['curl', '-sS', '--connect-timeout', '5', '--max-time', '15', '-w', '%{stderr}%{http_code}',
                               url], capture_output=True)
        said = done.stderr.decode(errors='replace').strip()
        if done.returncode == 0 and said.endswith('200'):
            return done.stdout
        if done.returncode == 0 and said.endswith('404'):
            return None
    raise OSError(f'{url}: {said}')


def _candle(content: bytes) -> tuple[float, float]:
    """Close and quote volume of the only candle in a daily archive file."""
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        name, = archive.namelist()
        rows = [r for r in csv.reader(io.StringIO(archive.read(name).decode('utf-8'))) if r and r[0].isdigit()]
    row, = rows
    return float(row[4]), float(row[7])


def collect(day: date, cash: float, fetch=download) -> list[dict] | None:
    """Contracts that can be entered on `day`, or None while yesterday's files are not published yet."""
    before, rows = day - DAY, []
    for symbol in SYMBOLS:
        content = fetch(f'{ARCHIVE}/spot/daily/klines/{symbol}/1d/{symbol}-1d-{before}.zip')
        if content is None:
            return None
        spot, found = _candle(content)[0], 0
        for expiry in deliveries(day):
            days = (expiry - day).days
            if days < MIN_DAYS:
                continue
            code = f'{symbol}_{expiry:%y%m%d}'
            content = fetch(f'{ARCHIVE}/futures/um/daily/klines/{code}/1d/{code}-1d-{before}.zip')
            if content is None:
                continue
            found += 1
            future, volume = _candle(content)
            if volume < MIN_VOLUME:
                continue
            yearly = net_yield(future, spot, days)
            rows.append(dict(symbol=symbol, expiry=expiry.isoformat(), days=days, spot=spot, future=future,
                             premium=future / spot - 1, gain=COIN * (future / spot - 1 - ROUND_TRIP),
                             yearly=yearly, large=yearly > cash + EDGE))
        if not found:
            return None
    return rows


def update(folder: Path, notify, now: datetime, fetch=download) -> str:
    """Compute once per UTC day; announce a coin whose premium has just become large."""
    path, day = folder / 'premium.json', now.date()
    previous = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    if previous.get('day') == day.isoformat():
        return 'already computed today'
    cash = rate_on(daily_rates(folder / 'feeds/journal.jsonl'), day - 3 * DAY)
    rows = collect(day, cash, fetch)
    if rows is None:
        return 'yesterday is not published yet'
    was = {row['symbol'] for row in previous.get('rows', []) if row['large']}
    lines = [f"{row['symbol']}, фьючерс до {row['expiry']}: {row['yearly']:.1%} в год при безрисковых {cash:.1%}"
             for row in rows if row['large'] and row['symbol'] not in was]
    path.write_text(json.dumps(dict(day=day.isoformat(), cash=cash, rows=rows)), encoding='utf-8')
    if lines:
        notify('Большая разница цен (подсказка, способ НЕ прошёл проверку)\n' + '\n'.join(lines))
    return 'computed'
