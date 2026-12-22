"""Portfolio risk gate, independent of any strategy.

Exposures are signed notionals summed over every position, as fractions of equity. An order
that only shrinks positions without unhedging the book is always allowed, so a breach can
never trap the account in its risk. Anything unclear is rejected.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path


@dataclass(frozen=True)
class Limits:
    max_net_exposure: Decimal
    max_gross_exposure: Decimal
    max_drawdown: Decimal
    max_daily_loss: Decimal
    max_data_age_seconds: int


@dataclass(frozen=True)
class Account:
    equity: Decimal
    peak_equity: Decimal
    day_start_equity: Decimal
    positions: dict[str, Decimal]  # signed notional per 'SYMBOL/leg'
    data_age_seconds: int
    halted: bool = False  # latched by the caller after `halt`; only a person clears it


@dataclass(frozen=True)
class Verdict:
    allowed: bool
    reasons: tuple[str, ...] = field(default=())
    halt: bool = False


def load_limits(path: Path) -> Limits:
    values = json.loads(path.read_text(encoding='utf-8'))
    names = set(Limits.__dataclass_fields__)
    if not isinstance(values, dict) or set(values) != names:
        raise ValueError(f'risk limits must contain exactly {sorted(names)}')
    age = values.pop('max_data_age_seconds')
    try:
        numbers = {k: Decimal(v) for k, v in values.items() if isinstance(v, str)}
    except InvalidOperation as exc:
        raise ValueError('invalid risk limit') from exc
    if (len(numbers) != len(values) or type(age) is not int or age <= 0
            or not all(v.is_finite() and v > 0 for v in numbers.values())
            or numbers['max_drawdown'] >= 1 or numbers['max_daily_loss'] >= 1):
        raise ValueError('risk limits must be positive; loss limits below 1')
    return Limits(max_data_age_seconds=age, **numbers)


def check(limits: Limits, account: Account, order: dict[str, Decimal]) -> Verdict:
    """Judge signed notional changes; an empty order only reports whether to halt."""
    money = (account.equity, account.peak_equity, account.day_start_equity)
    if (not all(v.is_finite() for v in (*money, *account.positions.values(), *order.values()))
            or min(money) <= 0 or account.data_age_seconds < 0):
        return Verdict(False, ('INVALID_INPUT',))
    zero = Decimal(0)
    after = {k: account.positions.get(k, zero) + order.get(k, zero) for k in {*account.positions, *order}}
    net_before, net_after = abs(sum(account.positions.values(), zero)), abs(sum(after.values(), zero))
    drawdown = 1 - account.equity / max(account.peak_equity, account.equity)
    halt = drawdown >= limits.max_drawdown
    shrinks = all(v == 0 or (v * account.positions.get(k, zero) > 0 and abs(v) <= abs(account.positions[k]))
                  for k, v in after.items())
    if shrinks and net_after <= max(net_before, limits.max_net_exposure * account.equity):
        return Verdict(True, halt=halt)
    broken = dict(
        HALTED=account.halted,
        DRAWDOWN=halt,
        DAILY_LOSS=1 - account.equity / account.day_start_equity >= limits.max_daily_loss,
        STALE_DATA=account.data_age_seconds > limits.max_data_age_seconds,
        NET_EXPOSURE=net_after > limits.max_net_exposure * account.equity,
        GROSS_EXPOSURE=sum(map(abs, after.values()), zero) > limits.max_gross_exposure * account.equity)
    reasons = tuple(name for name, hit in broken.items() if hit)
    return Verdict(not reasons, reasons, halt)
