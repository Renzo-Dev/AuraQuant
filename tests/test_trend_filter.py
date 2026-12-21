import json
from dataclasses import replace
from decimal import Decimal as D, localcontext

import pytest

from auraquant.research import CONTEXT, parse_config
from auraquant.research_engine import simulate
from auraquant.research_evaluation import run_walk_forward
from test_research_evaluation import bars, cfg

BASE = dict(symbol='S', timeframe_seconds=3600, initial_cash='1000', fast_window=2, slow_window=3, fee_bps='0',
            slippage_bps='0', risk_fraction='0.01', max_position_fraction='0.5', stop_fraction='0.1',
            quantity_step='0.1')


def run(prices, split, **changes):
    data = bars(prices)
    with localcontext(CONTEXT):
        return simulate(data[split:], cfg(**changes), 'd', history=data[:split])


def test_config_key_is_optional_and_validated():
    assert parse_config(json.dumps(BASE)).trend_filter_window is None
    assert parse_config(json.dumps(dict(BASE, trend_filter_window=6))).trend_filter_window == 6
    for bad in (True, 2, 0, '6', 1.5):
        with pytest.raises(ValueError):
            parse_config(json.dumps(dict(BASE, trend_filter_window=bad)))


def test_reports_without_filter_do_not_mention_it():
    report = run([3, 2, 1, 4, 5, 6], 3)
    assert 'trend_filter_window' not in report['config']
    assert run([3, 2, 1, 4, 5, 6], 3, trend_filter_window=4)['config']['trend_filter_window'] == 4


def test_crossover_below_trend_average_is_not_entered():
    # At the crossover close 4 the 7-bar average is 10, so the filter (not missing history) blocks it.
    prices = [20, 20, 20, 3, 2, 1, 4, 5, 6]
    assert len(run(prices, 3)['fills']) == 1
    filtered = run(prices, 3, trend_filter_window=7)
    assert filtered['fills'] == [] and D(filtered['cash']) == 1000


def test_crossover_above_trend_average_matches_unfiltered():
    prices = [1] * 6 + [3, 2, 1, 4, 5, 6]
    assert run(prices, 6, trend_filter_window=6)['fills'] == run(prices, 6)['fills'] != []


def test_insufficient_trend_history_blocks_entry_but_not_exits():
    prices = [3, 2, 1, 4, 5, 6]
    assert run(prices, 3, trend_filter_window=50)['fills'] == []
    # Entry above trend, then a fall below the trend average without a down-cross keeps the position.
    # Last close 4 is below its 3-bar average 5 while fast 7 > slow 5: no exit signal.
    held = run([1, 1, 1, 3, 1, 10, 4], 3, trend_filter_window=3, stop_fraction=D('.5'))
    assert [f['side'] for f in held['fills']] == ['BUY']


def test_walk_forward_warms_up_on_trend_window():
    data = bars(list(range(1, 31)))
    report = run_walk_forward(data, cfg(trend_filter_window=10), 'h', folds=2)
    assert report['folds'][0]['test_start'] == data[10].open_time.isoformat()
    assert report['folds'][0]['warmup_start'] == data[0].open_time.isoformat()
    with pytest.raises(ValueError, match='insufficient'):
        run_walk_forward(data[:13], cfg(trend_filter_window=10), 'h', folds=2)
