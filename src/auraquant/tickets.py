"""Breakout trades with an entry, a stop and a target on the most traded coins. Research only, places no orders.

Rules and proof: docs/superpowers/specs/2026-12-23-trade-tickets-design.md.
"""
from __future__ import annotations

import random
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from .crosssection import DAY, EXCLUDED, MIN_DAYS, VOLUME_DAYS, _stamp, _table, summary

COINS, CHANNEL, ATR_DAYS, HOLD_DAYS, MAX_OPEN = 20, 20, 14, 10, 10
STOP, TARGET, RISK, MAX_SIZE = 2.0, 3.0, 0.01, 0.20
COST, DELIST_LOSS = 0.0015, 0.05
MAJORS = {'BTCUSDT', 'ETHUSDT'}
# Shares, funds and oil listed as perpetuals in 2026, found by name among the most traded contracts.
NOT_COINS = {f'{name}USDT' for name in (
    'AAOI AMD BZ CL CRCL DRAM EWY GOOGL INTC KORU LITE META MRVL MSTR MU MUU NBIS NVDA QQQ SAMSUNG SKHY SKHYNIX '
    'SNDK SNXX SOXL SOXS SPCX SPY TSLA').split()}


@dataclass(frozen=True)
class Bar:
    open: float
    high: float
    low: float
    close: float
    volume: float
    funding: float = 0.0


@dataclass(frozen=True)
class Signal:
    symbol: str
    side: int  # 1 buy, -1 sell
    atr: float


@dataclass
class Trade:
    symbol: str
    side: int
    opened: date
    entry: float
    stop: float
    target: float
    units: float
    risk: float  # money lost at the stop, before costs
    result: float = 0.0
    closed: date | None = None
    exit: float | None = None


Panel = dict[str, dict[date, Bar]]


def load(folder: Path, first: date, end: date) -> Panel:
    """Read archive files for [first, end). Files of later months are never opened."""
    bars: dict[str, dict[date, list[float]]] = defaultdict(dict)
    funding: dict[str, dict[date, float]] = defaultdict(lambda: defaultdict(float))
    pattern = re.compile(r'([A-Z0-9]+)-(1d|fundingRate)-(\d{4})-(\d\d)\.zip')
    for path in sorted(folder.iterdir()):
        match = pattern.fullmatch(path.name)
        if not match or match[1] in (EXCLUDED - MAJORS) | NOT_COINS:
            continue
        month = date(int(match[3]), int(match[4]), 1)
        if month >= end or month < first.replace(day=1):
            continue
        for row in _table(path):
            if match[2] == '1d':
                day = _stamp(row[0]).date()
                if first <= day < end and float(row[7]) > 0:
                    bars[match[1]][day] = [float(row[i]) for i in (1, 2, 3, 4, 7)]
            else:
                funding[match[1]][(_stamp(row[0]) - timedelta(minutes=1)).date()] += float(row[-1])
    return {s: {d: Bar(*v, funding[s].get(d, 0.0)) for d, v in days.items()} for s, days in bars.items()}


def members(panel: Panel, day: date) -> list[str]:
    """Most traded first, using only days before `day`."""
    ranked = []
    for symbol, days in panel.items():
        if day - DAY not in days or sum(d < day for d in days) < MIN_DAYS:
            continue
        volume = sum(days[day - k * DAY].volume for k in range(1, VOLUME_DAYS + 1) if day - k * DAY in days)
        ranked.append((-volume, symbol))
    return [s for _, s in sorted(ranked)[:COINS]]


def look(symbol: str, days: dict[date, Bar], day: date) -> tuple[Signal, bool] | None:
    """The coin as seen before `day` opens: its ATR and side, and whether it broke out. None without full history."""
    past = [days.get(day - k * DAY) for k in range(1, CHANNEL + 2)]
    if None in past:
        return None
    last, before = past[0], past[1:]
    atr = sum(max(b.high, p.close) - min(b.low, p.close) for b, p in zip(past, past[1:ATR_DAYS + 1])) / ATR_DAYS
    up, down = last.close > max(b.high for b in before), last.close < min(b.low for b in before)
    return Signal(symbol, -1 if down else 1, atr), up or down


def plan(panel: Panel, first: date, end: date) -> list[tuple[date, list[Signal], list[Signal]]]:
    """Per day: breakouts, and every coin that could be traded, both most traded first."""
    result, coins, day = [], [], first
    while day < end:
        if day.day == 1 or not coins:
            coins = members(panel, day)
        seen = [found for s in coins if day in panel[s] and (found := look(s, panel[s], day))]
        result.append((day, [s for s, broke in seen if broke], [s for s, _ in seen]))
        day += DAY
    return result


def _exit(trade: Trade, bar: Bar, day: date, hold: int = HOLD_DAYS) -> float | None:
    side = trade.side
    if side * (bar.open - trade.stop) <= 0:
        return bar.open
    if side * ((bar.low if side > 0 else bar.high) - trade.stop) <= 0:
        return trade.stop
    if side * ((bar.high if side > 0 else bar.low) - trade.target) >= 0:
        return trade.target
    return bar.close if (day - trade.opened).days >= hold - 1 else None


def replay(panel: Panel, days: list, luck: random.Random | None = None,
           size: float = 1.0, partial: date | None = None, still_open: list | None = None,
           exits: tuple[float, float, int] = (STOP, TARGET, HOLD_DAYS)) -> tuple[list[tuple[date, float]], list[Trade]]:
    """Daily account value starting at 1, and closed trades. `luck` replaces coins and sides, not days or counts.

    `size` scales both the risk per trade and the largest position. On the `partial` day, whose candle
    is not finished, the time limit does not close trades. `still_open` receives the trades left at the end."""
    stop, target, hold = exits
    cash, held, curve, closed = 1.0, {}, [], []
    value = 1.0
    for day, broke, possible in days:
        signals = broke
        if luck and broke:
            signals = [Signal(s.symbol, luck.choice((1, -1)), s.atr) for s in luck.sample(possible, len(broke))]
        for signal in signals:
            if signal.symbol in held or len(held) >= MAX_OPEN or signal.atr <= 0:
                continue
            price, distance = panel[signal.symbol][day].open, stop * signal.atr
            if signal.side > 0 and distance >= price:
                continue
            units = size * min(RISK * value / distance, MAX_SIZE * value / price)
            held[signal.symbol] = Trade(signal.symbol, signal.side, day, price, price - signal.side * distance,
                                        price + signal.side * target * signal.atr, units, units * distance,
                                        -units * price * COST)
            cash -= units * price * COST
        floating = 0.0
        for symbol, trade in list(held.items()):
            bar = panel[symbol][day]
            paid = trade.side * trade.units * bar.close * bar.funding
            price, extra = _exit(trade, bar, day, hold), 0.0
            if day == partial and price == bar.close and price not in (trade.stop, trade.target, bar.open):
                price = None
            if price is None and day + DAY not in panel[symbol] and day != days[-1][0]:
                price, extra = bar.close, DELIST_LOSS
            gain = trade.side * trade.units * ((bar.close if price is None else price) - trade.entry)
            if price is None:
                cash -= paid
                trade.result -= paid
                floating += gain
                continue
            change = gain - paid - trade.units * price * (COST + extra)
            cash += change
            trade.result += change
            trade.closed, trade.exit = day, price
            closed.append(trade)
            del held[symbol]
        value = cash + floating
        if value <= 0:
            raise ValueError(f'{day}: account exhausted')
        curve.append((day, value))
    if still_open is not None:
        still_open.extend(held.values())
    return curve, closed


YEARLY, MAX_DRAWDOWN, LUCK_RUNS, LUCK_LEVEL = 0.03, 0.20, 1000, 0.975
_shared: dict = {}


def _lucky(seed: int) -> float:
    try:
        return replay(_shared['panel'], _shared['days'], random.Random(seed), _shared['size'], exits=_shared['exits'])[0][-1][1] - 1
    except ValueError:
        return -1.0


def evaluate(panel: Panel, days: list, needed_years: int, runs: int = LUCK_RUNS, size: float = 1.0,
             exits: tuple[float, float, int] = (STOP, TARGET, HOLD_DAYS)) -> dict:
    from multiprocessing import get_context

    _shared.update(panel=panel, days=days, size=size, exits=exits)
    with get_context('fork').Pool(3) as pool:
        luck = sorted(pool.map(_lucky, range(runs), chunksize=20))
    curve, trades = replay(panel, days, size=size, exits=exits)
    result = summary(curve)
    spans = defaultdict(int)
    for day, _ in curve:
        spans[day.year] += 1
    good = sum(result['years'][y] >= YEARLY * min(1.0, spans[y] / 365) for y in spans)
    beaten = sum(result['total'] > x for x in luck) / len(luck)
    in_risk = [t.result / t.risk for t in trades]
    return dict(result, good_years=good, luck_beaten=beaten, luck_median=luck[len(luck) // 2], trades=len(trades),
                trades_per_week=len(trades) / len(curve) * 7, winners=sum(r > 0 for r in in_risk) / len(in_risk),
                mean_result_in_risk=sum(in_risk) / len(in_risk),
                passed=good >= needed_years and result['max_drawdown'] < MAX_DRAWDOWN and beaten >= LUCK_LEVEL)
