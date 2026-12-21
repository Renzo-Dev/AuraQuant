import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D, localcontext

import pytest

from auraquant.carry import CarryBar, build_bars, simulate_carry
from auraquant.domain import Candle
from auraquant.research import CONTEXT, parse_config
from auraquant.research_evaluation import run_walk_forward

START = datetime(2024, 1, 1, tzinfo=timezone.utc)  # 4h bars; funding at 00, 08, 16 UTC
STEP = timedelta(hours=4)
BASE = dict(strategy='carry', symbol='S', timeframe_seconds=14400, initial_cash='1000', spot_fee_bps='0',
            futures_fee_bps='0', slippage_bps='0', quantity_step='0.001', margin_fraction='0.5',
            maintenance_margin_rate='0.004', rebalance_band='0.5', funding_window=0, funding_threshold='0')


def cfg(**changes):
    return parse_config(json.dumps(dict(BASE, **changes)))


def bars(n, spot=100, fut=None, rate='0.001', highs=None, start=START):
    """Flat or scripted prices; funding at every 8h boundary."""
    result = []
    for i in range(n):
        t = start + STEP * i
        s = D(str(spot[i] if isinstance(spot, list) else spot))
        f = D(str((fut or spot)[i] if isinstance(fut or spot, list) else (fut or spot)))
        high = D(str(highs[i])) if highs and highs[i] is not None else f
        r = rate[i] if isinstance(rate, list) else rate
        funding = D(r) if t.hour % 8 == 0 else None
        result.append(CarryBar(t, s, s, s, s, D(1), f, max(f, high), f, f, funding))
    return result


def run(data, split=1, **changes):
    with localcontext(CONTEXT):
        return simulate_carry(data[split:], cfg(**changes), 'h', history=data[:split])


def entry_index(report):
    return report['fills'][0]['timestamp']


def test_config_validation():
    assert cfg().max_position_fraction == D('0.5') and cfg().fee_bps == D('0')
    for bad in (dict(margin_fraction='1'), dict(margin_fraction='0'), dict(funding_window=-1),
                dict(funding_window=True), dict(rebalance_band='1'), dict(maintenance_margin_rate='0.5'),
                dict(unknown=1)):
        with pytest.raises(ValueError):
            cfg(**bad)


def test_build_bars_alignment_and_completeness():
    spot = [Candle(START + STEP * i, D(1), D(1), D(1), D(1), D(1)) for i in range(6)]
    funding = [(START + timedelta(hours=8 * i), D('0.0001')) for i in range(3)]
    built = build_bars(spot, spot, funding, 14400)
    assert [b.funding is not None for b in built] == [True, False, True, False, True, False]
    with pytest.raises(ValueError, match='align'):
        build_bars(spot, spot[1:], funding, 14400)
    with pytest.raises(ValueError, match='funding'):
        build_bars(spot, spot, funding[:2], 14400)
    with pytest.raises(ValueError, match='funding'):
        build_bars(spot, spot, [(START + timedelta(hours=1), D(0))] + funding[1:], 14400)


def test_flat_market_collects_funding_by_hand():
    # Entry decided at the first UTC day close (bar 5, 20:00), executed at 00:00 next day.
    data = bars(6 + 6)
    report = run(data)
    assert entry_index(report) == (START + timedelta(days=1)).isoformat()
    # 1000 split 50/50 -> 5 BTC spot and 5 BTC short at 100; payments at day-2 08:00 and 16:00
    # (the payment at the entry open itself is not earned). 5 * 100 * 0.001 = 0.5 each.
    assert D(report['funding_income']) == D('1.0')
    assert D(report['final_equity']) == D('1001.0')


def test_negative_funding_costs_money():
    report = run(bars(12, rate='-0.001'))
    assert D(report['funding_income']) == D('-1.0')
    assert D(report['final_equity']) == D('999.0')


def test_price_moves_are_hedged():
    prices = [100] * 7 + [110, 120, 90, 80, 100]
    report = run(bars(12, spot=prices, rate='0'))
    equities = [D(e['equity']) for e in report['equity_curve']]
    assert all(e == 1000 for e in equities)


def test_basis_and_costs_by_hand():
    # Perp trades at 101 vs spot 100 on entry; fees 10 bps spot, 5 bps futures, slippage 0.
    data = bars(12, spot=100, fut=101, rate='0')
    report = run(data, spot_fee_bps='10', futures_fee_bps='5')
    entry = report['fills'][:2]
    spot_cost = D(entry[0]['price']) * D(entry[0]['quantity']) + D(entry[0]['fee'])
    assert D(entry[0]['quantity']) == D(entry[1]['quantity']) == D('4.995')  # floor(500 / 100.1, 0.001)
    assert spot_cost <= 500
    assert D(entry[1]['fee']) == D('101') * D('4.995') * D('0.0005')
    assert D(report['fees']) == D(entry[0]['fee']) + D(entry[1]['fee'])


def test_liquidation_loses_margin_and_closes_spot_next_open():
    highs = [None] * 8 + [250] + [None] * 3
    prices = [100] * 8 + [190, 190, 190, 190]
    report = run(bars(12, spot=prices, fut=prices, rate='0', highs=highs))
    reasons = [f['reason'] for f in report['fills']]
    assert reasons == ['ENTER', 'ENTER', 'LIQUIDATION', 'EXIT_UNHEDGED']
    assert report['liquidations'] == 1
    # 500 margin lost; 5 spot sold at 190 = 950 cash.
    assert D(report['final_equity']) == D('950')


def test_funding_filter_and_warmup():
    neg = run(bars(18, rate='-0.0001'), funding_window=3)
    assert neg['fills'] == []
    data = bars(18, rate='0.0001')
    on = run(data, split=6, funding_window=3)
    # Warmup ends on a day close; its decision must not execute at the first test open.
    assert all(f['timestamp'] != data[6].open_time.isoformat() for f in on['fills'])
    assert on['fills'] and entry_index(on) == (START + timedelta(days=2)).isoformat()


def test_rebalance_when_margin_ratio_leaves_band():
    prices = [100] * 7 + [160] * 11
    report = run(bars(18, spot=prices, rate='0'))
    assert 'REBALANCE' in {f['reason'] for f in report['fills']}
    assert report['rebalances'] >= 1


def test_deterministic_context_and_walk_forward():
    data = bars(60, rate='0.0002')
    with localcontext() as context:
        context.prec = 4
        loose = simulate_carry(data[1:], cfg(), 'h', history=data[:1])
    assert loose == run(data)
    report = run_walk_forward(data, cfg(funding_window=3), 'h', folds=2)
    assert report['folds'][0]['test_start'] == data[7].open_time.isoformat()
