"""A virtual account that follows the recorded daily signals. No orders and no real money.

It uses only signals written down on their own day, and trades each one at the next recorded day's price, so it
never gets a price that was already gone when the signal appeared. Half of the account goes to each coin, at the
size the signal gave. Futures funding is not counted.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

START = 10_000.0
COST = 0.0015  # fee and slippage on the traded amount


def account(records: list[dict]) -> dict:
    """Daily value of the account, trades made, and the value of simply holding the coins."""
    days: dict[str, dict[str, dict]] = defaultdict(dict)
    for record in records:
        days[record['day']].setdefault(record['symbol'], record)  # the first record of a day is the honest one
    symbols = sorted({record['symbol'] for record in records})
    complete = [(day, rows) for day, rows in sorted(days.items()) if len(rows) == len(symbols)]
    cash, units, curve, trades = START, dict.fromkeys(symbols, 0.0), [], 0
    signal, first = None, None
    for day, rows in complete:
        prices = {symbol: float(rows[symbol]['price']) for symbol in symbols}
        first = first or prices
        value = cash + sum(units[s] * prices[s] for s in symbols)
        if signal:
            for s in symbols:
                wanted = signal[s]['composite'] * signal[s]['size'] * value / len(symbols) / prices[s]
                moved = wanted - units[s]
                turned = (wanted > 0) - (wanted < 0) != (units[s] > 0) - (units[s] < 0)
                cash -= moved * prices[s] + abs(moved) * prices[s] * COST
                units[s], trades = wanted, trades + turned
            value = cash + sum(units[s] * prices[s] for s in symbols)
        holding = START * sum(prices[s] / first[s] for s in symbols) / len(symbols)
        curve.append((day, value, holding))
        signal = rows
    peak = drawdown = 0.0
    for _, value, _ in curve:
        peak = max(peak, value)
        drawdown = max(drawdown, 1 - value / peak)
    return dict(curve=curve, trades=trades, drawdown=drawdown)


def load(path: Path) -> dict:
    lines = path.read_text(encoding='utf-8').splitlines() if path.exists() else []
    return account([json.loads(line) for line in lines])
