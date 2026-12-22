import json
from dataclasses import replace
from decimal import Decimal as D

import pytest

from auraquant.research import parse_config, run_backtest
from auraquant.research_evaluation import run_walk_forward
from test_carry import START, bars

BASE = dict(strategy='tsmom', symbol='S', timeframe_seconds=14400, initial_cash='1000', fee_bps='0',
            slippage_bps='0', quantity_step='0.001', max_position_fraction='0.5', lookback=6, vol_window=6,
            target_volatility='1000', rebalance_band='0.2')


def cfg(**changes):
    return parse_config(json.dumps(dict(BASE, **changes)))


def ramp(step, n=24, rate='0'):
    prices = [100 + step * i for i in range(n)]
    return bars(n, spot=prices, fut=prices, rate=rate)


def test_uptrend_goes_long_and_downtrend_goes_short():
    up, down = run_backtest(ramp(1), cfg(), 'h'), run_backtest(ramp(-1), cfg(), 'h')
    assert D(up['quantity']) > 0 and D(up['total_return']) > 0
    assert D(down['quantity']) < 0 and D(down['total_return']) > 0
    assert up['fills'][0]['side'] == 'BUY' and down['fills'][0]['side'] == 'SELL'


def test_funding_is_paid_by_longs_and_received_by_shorts():
    assert D(run_backtest(ramp(1, rate='0.001'), cfg(), 'h')['funding_income']) < 0
    assert D(run_backtest(ramp(-1, rate='0.001'), cfg(), 'h')['funding_income']) > 0


def test_signal_uses_only_past_closes():
    data = ramp(1)
    changed = data[:13] + [replace(b, fut_close=D(1)) for b in data[13:]]
    first = run_backtest(data, cfg(), 'h')['fills'][0]
    assert run_backtest(changed, cfg(), 'h')['fills'][0] == first


def test_walk_forward_and_validation():
    assert len(run_walk_forward(ramp(1, n=60), cfg(), 'h', folds=2)['folds']) == 2
    for bad in (dict(lookback=0), dict(max_position_fraction='2'), dict(extra=1)):
        with pytest.raises(ValueError):
            cfg(**bad)
