"""Weekly long and short baskets of liquid perpetuals, delisted contracts included.

Design: docs/superpowers/specs/2026-12-23-cross-section-design.md. Floats are used throughout: the
result is a yes or no against wide margins, and the luck check needs a thousand replays.
"""

from __future__ import annotations

import csv
import io
import random
import re
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

UNIVERSE, SIDE, MIN_DAYS, VOLUME_DAYS = 50, 10, 60, 30
WEIGHT = 0.05
FEE, SLIPPAGE, DELIST_LOSS = 0.0005, 0.0020, 0.05
FUNDING_DAYS, STRENGTH_DAYS = 7, 28
DAY = timedelta(days=1)
# Majors by design; then stablecoins, indices, metals, energy, currencies and US listed products.
EXCLUDED = {'BTCUSDT', 'ETHUSDT', 'USDCUSDT', 'BUSDUSDT', 'TUSDUSDT', 'FDUSDUSDT', 'USD1USDT', 'USDEUSDT', 'USTUSDT',
            'USTCUSDT', 'BTCDOMUSDT', 'DEFIUSDT', 'FOOTBALLUSDT', 'BLUEBIRDUSDT', 'BTCSTUSDT', 'XAUUSDT', 'XAGUSDT',
            'XPTUSDT', 'XPDUSDT', 'PAXGUSDT', 'XAUTUSDT', 'EURUSDT', 'GBPUSDT', 'AUDUSDT'}


@dataclass(frozen=True)
class Day:
    open: float
    close: float
    volume: float  # quote volume
    funding: float = 0.0  # summed rates settled after 00:00 on this day, up to and including the next 00:00


Panel = dict[str, dict[date, Day]]


def _stamp(text: str) -> datetime:
    value = int(text)
    return datetime.fromtimestamp(value / (1_000_000 if value > 10**14 else 1000), timezone.utc)


def _table(path: Path) -> list[list[str]]:
    with zipfile.ZipFile(path) as archive:
        name, = archive.namelist()
        rows = list(csv.reader(io.StringIO(archive.read(name).decode('utf-8'))))
    return rows[1:] if rows and not rows[0][0].isdigit() else rows


def load_panel(folder: Path, first: date, end: date) -> Panel:
    """Read archive files for [first, end). Files of later months are never opened."""
    candles: dict[str, dict[date, list[float]]] = defaultdict(dict)
    funding: dict[str, dict[date, float]] = defaultdict(lambda: defaultdict(float))
    pattern = re.compile(r'([A-Z0-9]+)-(1d|fundingRate)-(\d{4})-(\d\d)\.zip')
    for path in sorted(folder.iterdir()):
        match = pattern.fullmatch(path.name)
        if not match or match[1] in EXCLUDED:
            continue
        month = date(int(match[3]), int(match[4]), 1)
        if month >= end or month < first.replace(day=1):
            continue
        for row in _table(path):
            if match[2] == '1d':
                day = _stamp(row[0]).date()
                if first <= day < end and float(row[7]) > 0:
                    candles[match[1]][day] = [float(row[1]), float(row[4]), float(row[7])]
            else:
                # A payment at 00:00 belongs to positions held through the previous day.
                day = (_stamp(row[0]) - timedelta(minutes=1)).date()
                funding[match[1]][day] += float(row[-1])
    return {s: {d: Day(*v, funding[s].get(d, 0.0)) for d, v in days.items()} for s, days in candles.items()}


def universe(panel: Panel, day: date) -> list[str]:
    """Most traded contracts over the 30 days before `day`, alive on the previous day and on `day`'s open."""
    ranked = []
    for symbol, days in panel.items():
        if day - DAY not in days or sum(d < day for d in days) < MIN_DAYS:
            continue
        volume = sum(days[day - k * DAY].volume for k in range(1, VOLUME_DAYS + 1) if day - k * DAY in days)
        ranked.append((-volume, symbol))
    return [s for _, s in sorted(ranked)[:UNIVERSE]]


def score(rule: str, days: dict[date, Day], day: date) -> float | None:
    """Higher means long. None when the contract lacks a complete history for the rule."""
    if rule == 'funding':
        window = [days.get(day - k * DAY) for k in range(1, FUNDING_DAYS + 1)]
        return None if None in window else -sum(d.funding for d in window)
    past = days.get(day - (STRENGTH_DAYS + 1) * DAY)
    return None if past is None else days[day - DAY].close / past.close - 1


@dataclass(frozen=True)
class Week:
    start: date
    end: date
    names: list[str]       # members that can be ranked by both rules and trade at the open
    order: dict[str, list[str]]  # per rule, names from most short to most long


def weeks(panel: Panel, first: date, end: date) -> list[Week]:
    day = first + timedelta(days=-first.weekday() % 7)
    result, members, month = [], [], None
    while day < end:
        if (day.year, day.month) != month:
            members, month = universe(panel, day), (day.year, day.month)
        names, scores = [], {'funding': {}, 'strength': {}}
        for symbol in members:
            days = panel[symbol]
            if day not in days or day - DAY not in days:
                continue
            values = {rule: score(rule, days, day) for rule in scores}
            if None in values.values():
                continue
            names.append(symbol)
            for rule, value in values.items():
                scores[rule][symbol] = value
        if len(names) < 2 * SIDE:
            raise ValueError(f'{day}: only {len(names)} contracts can be ranked')
        result.append(Week(day, min(day + 7 * DAY, end), names,
                           {r: sorted(names, key=lambda s: (v[s], s)) for r, v in scores.items()}))
        day += 7 * DAY
    return result


def replay(panel: Panel, plan: list[Week], choose) -> list[tuple[date, float]]:
    """Daily equity, starting at 1. `choose(week)` returns (longs, shorts)."""
    cash, held, curve = 1.0, {}, []  # held: symbol -> signed units
    for week in plan:
        longs, shorts = choose(week)
        equity = cash + sum(q * panel[s][week.start].open for s, q in held.items())
        wanted = {s: WEIGHT * equity * sign / panel[s][week.start].open
                  for group, sign in ((longs, 1), (shorts, -1)) for s in group}
        for symbol in {*held, *wanted}:
            change = wanted.get(symbol, 0.0) - held.get(symbol, 0.0)
            price = panel[symbol][week.start].open
            cash -= change * price + abs(change) * price * (FEE + SLIPPAGE)
        held = wanted
        day = week.start
        while day < week.end:
            value = 0.0
            for symbol in list(held):
                units, bar = held[symbol], panel[symbol][day]
                cash -= units * bar.close * bar.funding
                if day + DAY not in panel[symbol] and day + DAY < plan[-1].end:
                    cash += units * bar.close - abs(units) * bar.close * (FEE + SLIPPAGE + DELIST_LOSS)
                    del held[symbol]
                else:
                    value += units * bar.close
            if cash + value <= 0:
                raise ValueError(f'{day}: equity exhausted')
            curve.append((day, cash + value))
            day += DAY
    return curve


def by_rule(rule: str):
    return lambda week: (week.order[rule][-SIDE:], week.order[rule][:SIDE])


def by_luck(seed: int):
    generator = random.Random(seed)

    def choose(week: Week):
        drawn = generator.sample(week.names, 2 * SIDE)
        return drawn[:SIDE], drawn[SIDE:]
    return choose


def summary(curve: list[tuple[date, float]]) -> dict:
    peak, drawdown, last, years = 1.0, 0.0, 1.0, {}
    for day, equity in curve:
        peak = max(peak, equity)
        drawdown = max(drawdown, 1 - equity / peak)
        years[day.year] = equity
    returns = {}
    for year, equity in years.items():
        returns[year], last = equity / last - 1, equity
    return dict(total=curve[-1][1] - 1, max_drawdown=drawdown, years=returns)


HURDLE, MAX_DRAWDOWN, LUCK_RUNS, LUCK_LEVEL = 0.03, 0.20, 1000, 0.975
_shared: dict = {}


def cash_rates(journal: Path) -> dict[int, float]:
    """Average effective federal funds rate per year, from the collected DFF series."""
    import json

    latest = {}
    for line in journal.read_text(encoding='utf-8').splitlines():
        row = json.loads(line)
        if row['source'] == 'DFF':
            latest[row['key']] = float(row['value'])
    years = defaultdict(list)
    for key, value in latest.items():
        years[int(key[:4])].append(value / 100)
    return {year: sum(v) / len(v) for year, v in years.items()}


def _lucky(seed: int) -> float:
    try:
        return replay(_shared['panel'], _shared['plan'], by_luck(seed))[-1][1] - 1
    except ValueError:  # equity exhausted
        return -1.0


def evaluate(panel: Panel, plan: list[Week], rates: dict[int, float], needed_years: int, runs: int = LUCK_RUNS) -> dict:
    from multiprocessing import get_context

    _shared.update(panel=panel, plan=plan)
    with get_context('fork').Pool(3) as pool:
        luck = sorted(pool.map(_lucky, range(runs), chunksize=20))
    result = dict(luck_median=luck[len(luck) // 2])
    for rule in ('funding', 'strength'):
        s = summary(replay(panel, plan, by_rule(rule)))
        days = defaultdict(int)
        for week in plan:
            for k in range((week.end - week.start).days):
                days[(week.start + k * DAY).year] += 1
        hurdles = {y: (rates[y] + HURDLE) * min(1.0, days[y] / 365) for y in s['years']}
        good = sum(s['years'][y] > hurdles[y] for y in hurdles)
        beaten = sum(s['total'] > x for x in luck) / len(luck)
        result[rule] = dict(s, hurdles=hurdles, good_years=good, luck_beaten=beaten,
                            passed=good >= needed_years and s['max_drawdown'] < MAX_DRAWDOWN and beaten >= LUCK_LEVEL)
    return result
