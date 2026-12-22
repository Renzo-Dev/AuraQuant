import json
from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path

import pytest

from auraquant.risk import Account, check, load_limits

LIMITS = load_limits(Path(__file__).parents[1] / 'risk-limits.json')
FLAT = Account(equity=D(1000), peak_equity=D(1000), day_start_equity=D(1000), positions={}, data_age_seconds=60)
HEDGE = {'BTC/spot': D(500), 'BTC/perp': D(-500)}


def reasons(account, order):
    return check(LIMITS, account, order).reasons


def test_within_limits_is_allowed():
    assert check(LIMITS, FLAT, {'BTC/perp': D(200)}).allowed
    assert check(LIMITS, FLAT, HEDGE).allowed


def test_each_limit_blocks_new_risk():
    assert reasons(FLAT, {'BTC/perp': D(201)}) == ('NET_EXPOSURE',)
    assert reasons(FLAT, {'BTC/spot': D(600), 'BTC/perp': D(-600)}) == ('GROSS_EXPOSURE',)
    small = {'BTC/perp': D(10)}
    assert reasons(replace(FLAT, equity=D(900)), small) == ('DRAWDOWN', 'DAILY_LOSS')
    assert reasons(replace(FLAT, equity=D(980), peak_equity=D(980)), small) == ('DAILY_LOSS',)
    assert reasons(replace(FLAT, data_age_seconds=901), small) == ('STALE_DATA',)
    assert reasons(replace(FLAT, halted=True), small) == ('HALTED',)


def test_positions_are_summed_across_the_portfolio():
    account = replace(FLAT, positions={'BTC/perp': D(150)})
    assert reasons(account, {'ETH/perp': D(100)}) == ('NET_EXPOSURE',)


def test_reducing_risk_is_always_allowed_but_unhedging_is_not():
    broken = replace(FLAT, equity=D(800), positions=HEDGE, halted=True, data_age_seconds=10**6)
    assert check(LIMITS, broken, {'BTC/spot': D(-500), 'BTC/perp': D(500)}).allowed
    assert not check(LIMITS, broken, {'BTC/perp': D(500)}).allowed  # leaves naked spot
    assert not check(LIMITS, broken, {'BTC/spot': D(-900), 'BTC/perp': D(500)}).allowed  # flips the sign


def test_drawdown_breach_asks_to_halt():
    assert check(LIMITS, replace(FLAT, equity=D(900)), {}).halt
    assert not check(LIMITS, FLAT, {}).halt


def test_bad_numbers_fail_closed(tmp_path):
    for account in (replace(FLAT, equity=D('NaN')), replace(FLAT, equity=D(0)), replace(FLAT, data_age_seconds=-1)):
        assert reasons(account, {'BTC/perp': D(1)}) == ('INVALID_INPUT',)
    assert reasons(FLAT, {'BTC/perp': D('Infinity')}) == ('INVALID_INPUT',)
    path = tmp_path / 'l.json'
    for bad in ({}, dict(json.loads((Path(__file__).parents[1] / 'risk-limits.json').read_text()), max_drawdown='2')):
        path.write_text(json.dumps(bad))
        with pytest.raises(ValueError):
            load_limits(path)
