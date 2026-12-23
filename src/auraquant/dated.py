"""Cash and carry on dated futures: buy the coin, sell a quarterly future above it, hold to delivery.

Rules and proof: docs/superpowers/specs/2026-12-23-dated-futures-design.md. Research only, places no orders.
"""
from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from auraquant.crosssection import _table

COIN = 2 / 3
SPOT_COST, FUTURE_COST, DELIVERY_COST = 0.0015, 0.0015, 0.0005
ROUND_TRIP = 2 * SPOT_COST + FUTURE_COST + DELIVERY_COST
EDGE, MIN_DAYS, MIN_VOLUME = 0.03, 14, 1_000_000
CUT_BACK, LIQUIDATION = 0.25, 0.05
DAY = timedelta(days=1)


@dataclass
class Contract:
    expiry: date
    close: dict[date, float] = field(default_factory=dict)
    open: dict[date, float] = field(default_factory=dict)
    volume: dict[date, float] = field(default_factory=dict)
    mark_open: dict[date, float] = field(default_factory=dict)
    mark_high: dict[date, float] = field(default_factory=dict)


@dataclass
class Market:
    contracts: list[Contract]
    spot_open: dict[date, float]
    spot_close: dict[date, float]
    spot_delivery: dict[date, float]  # price at 08:00 UTC


@dataclass
class Sleeve:
    idle: float
    contract: Contract | None = None
    units: float = 0.0
    margin: float = 0.0
    mark: float = 0.0

    def equity(self, spot: float) -> float:
        return self.idle + self.units * spot + self.margin

    def settle(self, price: float) -> None:
        self.margin += self.units * (self.mark - price)
        self.mark = price


def load_market(folder: Path, symbol: str, spot_csv: Path, end: date) -> Market:
    """Read one coin for days before `end`. Files of later months are never opened."""
    contracts: dict[str, Contract] = {}
    pattern = re.compile(symbol + r'_(\d{6})-(mark|trade)-(\d{4})-(\d\d)\.zip')
    for path in sorted(folder.iterdir()):
        match = pattern.fullmatch(path.name)
        if not match or date(int(match[3]), int(match[4]), 1) >= end:
            continue
        code = match[1]
        contract = contracts.setdefault(code, Contract(date(2000 + int(code[:2]), int(code[2:4]), int(code[4:]))))
        for row in _table(path):
            day = datetime.fromtimestamp(int(row[0]) / 1000, timezone.utc).date()
            if day >= end or day > contract.expiry:
                continue
            if match[2] == 'mark':
                contract.mark_open[day], contract.mark_high[day] = float(row[1]), float(row[2])
            else:
                contract.open[day], contract.close[day], contract.volume[day] = float(row[1]), float(row[4]), float(row[7])
    market = Market(list(contracts.values()), {}, {}, {})
    with spot_csv.open(encoding='utf-8') as source:
        for row in csv.DictReader(source):
            day, hour = date.fromisoformat(row['timestamp'][:10]), row['timestamp'][11:13]
            if day >= end:
                continue
            if hour == '00':
                market.spot_open[day] = float(row['open'])
            elif hour == '08':
                market.spot_delivery[day] = float(row['open'])
            elif hour == '20':
                market.spot_close[day] = float(row['close'])
    return market


def daily_rates(journal: Path) -> dict[date, float]:
    latest = {}
    for line in journal.read_text(encoding='utf-8').splitlines():
        row = json.loads(line)
        if row['source'] == 'DFF':
            latest[date.fromisoformat(row['key'][:10])] = float(row['value']) / 100
    return latest


def rate_on(rates: dict[date, float], day: date) -> float:
    for back in range(10):
        if day - back * DAY in rates:
            return rates[day - back * DAY]
    raise ValueError(f'no federal funds rate near {day}')


def net_yield(future: float, spot: float, days: int) -> float:
    return COIN * (future / spot - 1 - ROUND_TRIP) * 365 / days


def choose(market: Market, day: date, hurdle: float) -> tuple[Contract, float] | None:
    """Best contract by yesterday's closes, if it clears the hurdle and can be traded today."""
    before, best = day - DAY, None
    for contract in market.contracts:
        days = (contract.expiry - day).days
        if days < MIN_DAYS or contract.volume.get(before, 0) < MIN_VOLUME or day not in contract.open:
            continue
        found = net_yield(contract.close[before], market.spot_close[before], days)
        if found > hurdle and (best is None or found > best[1]):
            best = contract, found
    return best


def _enter(sleeve: Sleeve, contract: Contract, spot: float, future: float, mark: float) -> None:
    money = sleeve.idle
    sleeve.contract, sleeve.units, sleeve.idle = contract, COIN * money / spot, 0.0
    sleeve.margin = money - sleeve.units * (spot * (1 + SPOT_COST) + future * FUTURE_COST)
    sleeve.mark = future
    sleeve.settle(mark)


def _resize(sleeve: Sleeve, units: float, money: float, spot: float) -> None:
    """Trade both legs to `units`, leaving the sleeve worth `money` less costs."""
    cost = abs(units - sleeve.units) * (spot * SPOT_COST + sleeve.mark * FUTURE_COST)
    sleeve.units, sleeve.margin = units, money - cost - units * spot


def replay(markets: dict[str, Market], rates: dict[date, float], first: date, end: date) -> dict:
    """Daily equity at 00:00 UTC opens from `first` to `end`, and what happened on the way."""
    sleeves = {name: Sleeve(1 / len(markets)) for name in markets}
    curve, events, held = [], [], 0
    day = first
    while day < end:
        spots = {name: market.spot_open[day] for name, market in markets.items()}
        for name, sleeve in sleeves.items():
            if sleeve.contract:
                sleeve.settle(sleeve.contract.mark_open.get(day, sleeve.contract.open.get(day, sleeve.mark)))
        total = sum(sleeve.equity(spots[name]) for name, sleeve in sleeves.items())
        curve.append((day, total))
        if day.month == day.day == 1 and day != first:
            for name, sleeve in sleeves.items():
                share = total / len(sleeves)
                if sleeve.contract:
                    _resize(sleeve, sleeve.units * share / sleeve.equity(spots[name]), share, spots[name])
                else:
                    sleeve.idle = share
        for name, sleeve in sleeves.items():
            market, spot = markets[name], spots[name]
            if sleeve.contract is None:
                found = choose(market, day, rate_on(rates, day - 3 * DAY) + EDGE)
                if found is None:
                    sleeve.idle *= 1 + rate_on(rates, day) / 365
                    continue
                contract = found[0]
                _enter(sleeve, contract, spot, contract.open[day], contract.mark_open.get(day, contract.open[day]))
                events.append((day, name, 'enter', contract.expiry.isoformat(), round(found[1], 4)))
            held += 1
            contract = sleeve.contract
            if day == contract.expiry:
                price = market.spot_delivery[day]
                sleeve.settle(price)
                sleeve.idle = sleeve.equity(price) - sleeve.units * price * (SPOT_COST + DELIVERY_COST)
                sleeve.contract, sleeve.units, sleeve.margin = None, 0.0, 0.0
                events.append((day, name, 'deliver', contract.expiry.isoformat(), None))
                continue
            if sleeve.margin < CUT_BACK * sleeve.units * sleeve.mark:
                money = sleeve.equity(spot)
                _resize(sleeve, COIN * money / spot, money, spot)
                events.append((day, name, 'cut back', contract.expiry.isoformat(), None))
            high = contract.mark_high.get(day, sleeve.mark)
            if sleeve.margin - sleeve.units * (high - sleeve.mark) <= LIQUIDATION * sleeve.units * high:
                sleeve.idle = sleeve.units * market.spot_close[day] * (1 - SPOT_COST)
                sleeve.contract, sleeve.units, sleeve.margin = None, 0.0, 0.0
                events.append((day, name, 'liquidated', contract.expiry.isoformat(), None))
        day += DAY
    # Last point: value at the final day's closes, without closing costs.
    last = end - DAY
    total = 0.0
    for name, sleeve in sleeves.items():
        if sleeve.contract:
            sleeve.settle(sleeve.contract.close.get(last, sleeve.mark))
        total += sleeve.equity(markets[name].spot_close[last])
    curve.append((end, total))
    return {'curve': curve, 'events': events, 'held': held / (len(curve) - 1) / len(markets)}


def evaluate(run: dict, rates: dict[date, float]) -> dict:
    curve = run['curve']
    marks = [curve[0]] + [point for point in curve[1:-1] if point[0].month == point[0].day == 1] + [curve[-1]]
    years = {}
    for (start, before), (stop, after) in zip(marks, marks[1:]):
        span = (stop - start).days
        cash = sum(rate_on(rates, start + n * DAY) for n in range(span)) / span * span / 365
        years[start.year] = {'return': after / before - 1, 'cash': cash, 'excess': after / before - 1 - cash}
    excess = sorted(year['excess'] for year in years.values())
    peak = drawdown = 0.0
    for _, value in curve:
        peak = max(peak, value)
        drawdown = max(drawdown, 1 - value / peak)
    kinds = defaultdict(int)
    for event in run['events']:
        kinds[event[2]] += 1
    tests = {'mean_excess_3pp': sum(excess) / len(excess) >= 0.03,
             'without_best_year_1pp': len(excess) > 1 and sum(excess[:-1]) / (len(excess) - 1) >= 0.01,
             'no_year_below_minus_1pp': excess[0] >= -0.01,
             'drawdown_below_10pct': drawdown < 0.10,
             'no_liquidation': kinds['liquidated'] == 0}
    return {'total': curve[-1][1] / curve[0][1] - 1, 'years': years, 'mean_excess': sum(excess) / len(excess),
            'mean_excess_without_best': sum(excess[:-1]) / max(1, len(excess) - 1), 'max_drawdown': drawdown,
            'time_in_position': run['held'], 'events': dict(kinds), 'tests': tests, 'passed': all(tests.values())}
