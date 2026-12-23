"""Daily trade tickets from public futures prices, recorded in an append-only journal. Places no orders.

The rule is the half-size version in docs/superpowers/specs/2026-12-23-trade-tickets-design.md. Funding is counted.
"""
from __future__ import annotations

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .crosssection import DAY, EXCLUDED
from .tickets import MAJORS, NOT_COINS, Bar, Panel, Signal, look, members, replay

START = date(2026, 12, 23)
SIZE = 0.5
HOSTS = ('https://fapi.binance.com', 'https://www.binance.com')
HISTORY = 45  # daily candles asked for each coin


def ask(path: str, tries: int = 6):
    """JSON from the public futures API. The network here comes and goes, so hosts are tried in turn."""
    said = ''
    for n in range(tries):
        done = subprocess.run(['curl', '-sS', '--fail', '--connect-timeout', '5', '--max-time', '15',
                               HOSTS[n % len(HOSTS)] + path], capture_output=True)
        if done.returncode == 0:
            try:
                return json.loads(done.stdout)
            except ValueError:
                said = 'not JSON'
        else:
            said = done.stderr.decode(errors='replace').strip()
    raise OSError(f'{path}: {said}')


def bybit_prices() -> dict[str, float]:
    """Last prices of Bybit's perpetuals, shown beside the tickets; the rule itself uses Binance."""
    done = subprocess.run(['curl', '-sS', '--fail', '--retry', '3', '--retry-all-errors', '--connect-timeout', '5',
                           '--max-time', '20', 'https://api.bybit.com/v5/market/tickers?category=linear'], capture_output=True)
    if done.returncode:
        raise OSError(f'bybit: {done.stderr.decode(errors="replace").strip()}')
    return {r['symbol']: float(r['lastPrice']) for r in json.loads(done.stdout)['result']['list'] if r['lastPrice']}


def _midnight(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp() * 1000)


def _day(stamp: int) -> date:
    return datetime.fromtimestamp(stamp / 1000, timezone.utc).date()


def _candles(rows: list) -> dict[date, list[float]]:
    return {_day(r[0]): [float(r[i]) for i in (1, 2, 3, 4, 7)] for r in rows if float(r[7]) > 0}


def choose_coins(first: date, get=ask) -> list[str]:
    """The month's most traded coins, from the days before its first day."""
    names = [s['symbol'] for s in get('/fapi/v1/exchangeInfo')['symbols']
             if s['contractType'] == 'PERPETUAL' and s['quoteAsset'] == 'USDT' and s['status'] == 'TRADING'
             and s.get('underlyingType') == 'COIN' and s['symbol'] not in (EXCLUDED - MAJORS) | NOT_COINS]
    load = lambda s: _candles(get(f'/fapi/v1/klines?symbol={s}&interval=1d&limit=65&endTime={_midnight(first) - 1}'))
    with ThreadPoolExecutor(12) as pool:
        panel = {s: {d: Bar(*v) for d, v in bars.items()} for s, bars in zip(names, pool.map(load, names))}
    return members(panel, first)


def _state(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


def _journal(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()] if path.exists() else []


def _panel(state: dict) -> Panel:
    return {s: {date.fromisoformat(d): Bar(*v, state['funding'].get(s, {}).get(d, 0.0)) for d, v in days.items()}
            for s, days in state['bars'].items()}


def update(folder: Path, now: datetime, get=ask, bybit=bybit_prices) -> str:
    """Refresh prices and write down each new day's signals once. Earlier lines are never changed."""
    path, book = folder / 'tickets.json', folder / 'tickets-journal.jsonl'
    state, journal, today = _state(path), _journal(book), now.date()
    state.setdefault('coins', {})
    months = {f'{START + n * DAY:%Y-%m}' for n in range((today - START).days + 1)}
    for month in sorted(months - set(state['coins'])):
        state['coins'][month] = choose_coins(date.fromisoformat(month + '-01'), get)
        path.write_text(json.dumps(state), encoding='utf-8')
    recent = {s for record in journal[-12:] for s in (x['symbol'] for x in record['signals'])}
    names = sorted(set(state['coins'][f'{today:%Y-%m}']) | recent
                   | ({s for m in months for s in state['coins'][m]} if not journal else set()))

    def prices(symbol: str):
        bars = _candles(get(f'/fapi/v1/klines?symbol={symbol}&interval=1d&limit={HISTORY}'))
        rates: dict[str, float] = {}
        since = _midnight(max(START, today - 30 * DAY)) + 60_000
        for r in get(f'/fapi/v1/fundingRate?symbol={symbol}&startTime={since}&limit=1000'):
            day = (datetime.fromtimestamp(r['fundingTime'] / 1000, timezone.utc) - timedelta(minutes=1)).date().isoformat()
            rates[day] = rates.get(day, 0.0) + float(r['fundingRate'])
        return bars, rates
    with ThreadPoolExecutor(8) as pool:
        loaded = dict(zip(names, pool.map(prices, names)))
    for symbol, (bars, rates) in loaded.items():
        state.setdefault('bars', {}).setdefault(symbol, {}).update({d.isoformat(): v for d, v in bars.items()})
        state.setdefault('funding', {}).setdefault(symbol, {}).update(rates)
    state['updated'] = now.isoformat()
    try:
        everything = bybit()
        state['bybit'] = {s: everything[s] for s in state['bars'] if s in everything}
    except (OSError, ValueError, KeyError):  # only an extra column
        state['bybit'] = None
    panel, lines = _panel(state), []
    day = date.fromisoformat(journal[-1]['day']) + DAY if journal else START
    while day <= today:
        signals = []
        for symbol in state['coins'][f'{day:%Y-%m}']:
            found = look(symbol, panel.get(symbol, {}), day) if day in panel.get(symbol, {}) else None
            if found and found[1]:
                bar = panel[symbol][day]
                signals.append(dict(symbol=symbol, side=found[0].side, atr=found[0].atr, open=bar.open,
                                    seen=bar.close if day == today else None))
        lines.append(dict(day=day.isoformat(), made_at=now.isoformat(), signals=signals))
        day += DAY
    path.write_text(json.dumps(state), encoding='utf-8')
    with book.open('a', encoding='utf-8') as stream:
        stream.writelines(json.dumps(line) + '\n' for line in lines)
    return f'{len(lines)} new days, {sum(len(x["signals"]) for x in lines)} signals'


def view(folder: Path) -> dict | None:
    """The virtual account according to the journal: daily value, closed and open trades, and last prices."""
    state, journal = _state(folder / 'tickets.json'), _journal(folder / 'tickets-journal.jsonl')
    if not journal or 'bars' not in state:
        return None
    panel, updated = _panel(state), datetime.fromisoformat(state['updated'])
    days = [(date.fromisoformat(r['day']), [Signal(s['symbol'], s['side'], s['atr']) for s in r['signals']], [])
            for r in journal]
    still_open: list = []
    curve, closed = replay(panel, days, size=SIZE, partial=updated.date(), still_open=still_open)
    price = {s: days_[max(days_)].close for s, days_ in panel.items() if days_}
    return dict(curve=curve, closed=closed, open=still_open, price=price, updated=updated, journal=journal, bybit=state.get('bybit'),
                coins=state['coins'][f'{updated:%Y-%m}'])
