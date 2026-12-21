import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D, localcontext

import pytest

from auraquant.domain import Candle
from auraquant.research import CONTEXT, config_to_dict, parse_config
from auraquant.research_engine import simulate
from auraquant.research_evaluation import run_walk_forward
from auraquant.vol_target import VolTargetConfig, realized_volatility, target_weight

BASE = dict(strategy='vol_target', symbol='S', timeframe_seconds=3600, initial_cash='1000', fee_bps='10',
            slippage_bps='5', quantity_step='0.001', max_position_fraction='0.2', vol_window=4,
            target_volatility='2', rebalance_band='0.2')
START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def cfg(**changes):
    return parse_config(json.dumps(dict(BASE, **changes)))


def hourly(closes, start=START):
    """Bars open at the previous close, so gaps and intrabar paths are trivial."""
    result, previous = [], D(str(closes[0]))
    for i, close in enumerate(closes):
        close = D(str(close))
        result.append(Candle(start + timedelta(hours=i), previous, max(previous, close), min(previous, close), close, D(1)))
        previous = close
    return result


def wave(n, base=100):
    pattern = [0, 3, -2, 4, -1, 2, -3, 1]
    return [base + pattern[i % len(pattern)] + i * D('0.1') for i in range(n)]


def test_config_parses_and_validates():
    config = cfg()
    assert isinstance(config, VolTargetConfig) and config.vol_window == 4
    assert config_to_dict(config)['strategy'] == 'vol_target'
    for bad in (dict(strategy='other'), dict(vol_window=1), dict(vol_window=True), dict(rebalance_band='1'),
                dict(target_volatility='0'), dict(max_position_fraction='1.5'), dict(extra=1)):
        with pytest.raises(ValueError):
            cfg(**bad)
    missing = dict(BASE)
    del missing['vol_window']
    with pytest.raises(ValueError):
        parse_config(json.dumps(missing))


def test_realized_volatility_and_weight_by_hand():
    with localcontext(CONTEXT):
        # returns +0.1 and -0.1: mean 0, sample variance 0.02
        vol = realized_volatility([D(100), D(110), D(99)], 2, D(100))
        assert abs(vol - D('0.02').sqrt() * 10) < D('1e-20')
        assert target_weight(D('0.5'), D('0.1'), D('0.2')) == D('0.2')   # capped
        assert target_weight(D('0.5'), D('0.05'), D('0.2')) == D('0.1')
        assert target_weight(D(0), D('0.05'), D('0.2')) == D('0.2')      # flat prices: cap


def test_rebalances_only_after_daily_close_at_next_open():
    bars = hourly(wave(24 * 4))
    report = simulate(bars[5:], cfg(rebalance_band='0'), 'h', history=bars[:5])
    assert report['fills']
    assert all(datetime.fromisoformat(f['timestamp']).hour == 0 for f in report['fills'])
    assert report['fills'][0]['timestamp'] == (START + timedelta(days=1)).isoformat()


def test_warmup_never_trades_at_first_test_open():
    bars = hourly(wave(24 * 3))
    split = 24  # last warmup bar is a daily close; its signal must not execute
    report = simulate(bars[split:], cfg(rebalance_band='0'), 'h', history=bars[:split])
    assert all(f['timestamp'] != bars[split].open_time.isoformat() for f in report['fills'])


def test_band_suppresses_small_adjustments():
    bars = hourly(wave(24 * 6))
    eager = simulate(bars[5:], cfg(rebalance_band='0'), 'h', history=bars[:5])
    lazy = simulate(bars[5:], cfg(rebalance_band='0.9'), 'h', history=bars[:5])
    assert len(lazy['fills']) < len(eager['fills'])
    assert len(lazy['fills']) >= 1


def test_accounting_invariants():
    bars = hourly(wave(24 * 6))
    report = simulate(bars[5:], cfg(rebalance_band='0', max_position_fraction='0.9', target_volatility='50'), 'h',
                      history=bars[:5])
    fees = sum(D(f['fee']) for f in report['fills'])
    assert fees == D(report['fees'])
    assert D(report['cash']) >= 0
    for fill in report['fills']:
        assert D(fill['position_value']) <= D(fill['equity']) * D('0.9')
    quantity = sum(D(f['quantity']) * (1 if f['side'] == 'BUY' else -1) for f in report['fills'])
    assert quantity == D(report['quantity'])
    final = D(report['cash']) + quantity * bars[-1].close
    assert final == D(report['final_equity'])
    assert len(report['equity_curve']) == len(bars) - 5


def test_deterministic_and_context_independent():
    bars = hourly(wave(24 * 4))
    with localcontext() as context:
        context.prec = 5
        loose = simulate(bars[5:], cfg(), 'h', history=bars[:5])
    assert loose == simulate(bars[5:], cfg(), 'h', history=bars[:5])


def test_walk_forward_uses_vol_window_warmup():
    bars = hourly(wave(24 * 5))
    report = run_walk_forward(bars, cfg(), 'h', folds=3)
    assert report['folds'][0]['test_start'] == bars[5].open_time.isoformat()
    assert {'benchmark', 'capped_benchmark'} <= set(report['folds'][0])
