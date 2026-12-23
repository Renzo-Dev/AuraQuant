"""Trades against a sharp one-day move, optionally only when open interest vanished with it. Research only.

Rules and proof: docs/superpowers/specs/2026-12-23-bounce-design.md. Accounting is shared with tickets.py.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from .crosssection import DAY, _table
from .tickets import ATR_DAYS, Bar, Panel, Signal, members

MOVE, FLUSH = 2.0, 0.10
EXITS = (2.0, 2.0, 3)


def _atr(past: list[Bar]) -> float:
    """Mean true range of the first ATR_DAYS bars; `past` runs from newest to oldest."""
    return sum(max(b.high, p.close) - min(b.low, p.close) for b, p in zip(past, past[1:ATR_DAYS + 1])) / ATR_DAYS


def look(symbol: str, days: dict[date, Bar], day: date) -> tuple[Signal, bool] | None:
    """The coin before `day` opens: the side against yesterday's move, and whether that move was sharp."""
    past = [days.get(day - k * DAY) for k in range(1, ATR_DAYS + 3)]
    if None in past:
        return None
    move = past[0].close - past[1].close
    return Signal(symbol, -1 if move > 0 else 1, _atr(past)), abs(move) >= MOVE * _atr(past[1:]) > 0


def plan(panel: Panel, first: date, end: date) -> list[tuple[date, list[Signal], list[Signal]]]:
    result, coins, day = [], [], first
    while day < end:
        if day.day == 1 or not coins:
            coins = members(panel, day)
        seen = [found for s in coins if day in panel[s] and (found := look(s, panel[s], day))]
        result.append((day, [s for s, sharp in seen if sharp], [s for s, _ in seen]))
        day += DAY
    return result


def flushed(path: Path) -> bool:
    """Whether open interest, in coins, fell by at least FLUSH during the day of this archive file."""
    if not path.exists():
        return False
    rows = sorted((r[0], float(r[2])) for r in _table(path) if r[2] and r[2][0].isdigit())
    return len(rows) > 1 and rows[0][1] > 0 and rows[-1][1] <= (1 - FLUSH) * rows[0][1]


def metrics(folder: Path, symbol: str, day: date) -> Path:
    return folder / f'{symbol}-metrics-{day}.zip'


def cascades(days: list, folder: Path) -> list:
    """Keep the signals whose sharp day also lost open interest."""
    return [(day, [s for s in sharp if flushed(metrics(folder, s.symbol, day - DAY))], seen) for day, sharp, seen in days]
