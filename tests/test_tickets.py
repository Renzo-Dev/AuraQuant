import random
from datetime import date, timedelta

import pytest

from auraquant import tickets
from auraquant.tickets import Bar, COST, Signal, look, replay

FIRST, DAY = date(2021, 3, 1), timedelta(days=1)


def world(*bars, funding=0.0):
    """One coin with the given (open, high, low, close) days, a buy signal with ATR 5 before the first of them."""
    panel = {'X': {FIRST + n * DAY: Bar(*b, 1e6, funding) for n, b in enumerate(bars)}}
    return panel, lambda side: [(FIRST + n * DAY, [Signal('X', side, 5.0)] if n == 0 else [], []) for n in range(len(bars))]


def run(side, *bars, **kw):
    panel, days = world(*bars, **kw)
    return replay(panel, days(side))


FLAT = (100, 101, 99, 100)


def test_target_and_stop_pay_what_the_ticket_says():
    curve, (win,) = run(1, FLAT, (100, 116, 100, 114), FLAT)
    assert (win.stop, win.target) == (90, 115)
    assert curve[-1][1] == pytest.approx(1 + win.units * (15 - 100 * COST - 115 * COST))
    curve, (loss,) = run(1, FLAT, (100, 101, 89, 95), FLAT)
    assert loss.result == pytest.approx(-0.01 - loss.units * 190 * COST) and curve[-1][1] == pytest.approx(1 + loss.result)


def test_short_is_the_mirror():
    _, (win,) = run(-1, FLAT, (100, 100, 84, 86), FLAT)
    assert (win.stop, win.target) == (110, 85) and win.result > 0
    _, (loss,) = run(-1, FLAT, (100, 111, 99, 100), FLAT)
    assert loss.result < -0.01


def test_worst_case_is_assumed_inside_a_day():
    _, (both,) = run(1, (100, 120, 80, 110), FLAT)
    assert both.result < 0
    _, (gap,) = run(1, FLAT, (80, 120, 80, 110), FLAT)
    assert gap.result == pytest.approx(-gap.units * (20 + 180 * COST))


def test_time_exit_on_the_tenth_day_and_funding_is_paid():
    _, (trade,) = run(1, *[FLAT] * 12)
    assert trade.result == pytest.approx(-trade.units * 200 * COST)
    _, (paid,) = run(1, *[FLAT] * 12, funding=0.001)
    assert paid.result == pytest.approx(trade.result - 10 * paid.units * 100 * 0.001)


def test_delisted_contract_costs_extra():
    panel, days = world(FLAT, FLAT)
    plan = days(1) + [(FIRST + 2 * DAY, [], [])]
    _, (trade,) = replay(panel, plan)
    assert trade.result == pytest.approx(-trade.units * (200 * COST + 100 * 0.05))


def test_signal_uses_only_the_past():
    days = {FIRST + n * DAY: Bar(*FLAT, 1e6) for n in range(25)}
    day = FIRST + 22 * DAY
    assert look('X', days, day)[1] is False
    days[day] = Bar(100, 200, 100, 200, 1e6)
    assert look('X', days, day)[1] is False
    signal, broke = look('X', days, day + DAY)
    assert broke and signal.side == 1 and signal.atr == pytest.approx((13 * 2 + 100) / 14)
    days[day] = Bar(100, 100, 50, 50, 1e6)
    assert look('X', days, day + DAY)[0].side == -1
    del days[FIRST + 10 * DAY]
    assert look('X', days, day + DAY) is None


def test_luck_keeps_days_and_counts():
    panel = {s: {FIRST + n * DAY: Bar(*FLAT, 1e6) for n in range(12)} for s in 'ABC'}
    signals = [Signal(s, 1, 5.0) for s in 'ABC']
    plan = [(FIRST + n * DAY, signals[:2] if n == 0 else [], signals) for n in range(12)]
    _, trades = replay(panel, plan, random.Random(1))
    assert len(trades) == 2 and {t.opened for t in trades} == {FIRST}


def test_half_size_halves_the_trade():
    panel, days = world(FLAT, (100, 116, 100, 114), FLAT)
    (full,), (half,) = (replay(panel, days(1), size=s)[1] for s in (1.0, 0.5))
    assert half.units == pytest.approx(full.units / 2) and half.result == pytest.approx(full.result / 2)
