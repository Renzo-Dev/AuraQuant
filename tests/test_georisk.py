import json
from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from auraquant.georisk import agreed, attach_risk, luck_check, simulate_georisk
from auraquant.research import parse_config
from auraquant.research_evaluation import run_walk_forward
from auraquant.riskindex import LAGS, RiskIndex, fetch, load, to_csv
from auraquant.tsmom import simulate_momentum
from test_carry import START, bars

TREND = dict(strategy='tsmom', symbol='S', timeframe_seconds=14400, initial_cash='1000', fee_bps='5', slippage_bps='5',
             quantity_step='0.001', max_position_fraction='0.5', lookback=6, vol_window=6, target_volatility='0.3',
             rebalance_band='0.2')
GEO = dict(TREND, strategy='georisk', risk_variant='geo', risk_sha256='x')


class Fixed:
    def __init__(self, score):
        self.score = score if callable(score) else lambda _day: score


def cfg(values):
    return parse_config(json.dumps(values))


def wave(n=300):
    prices = [100 + 20 * ((i % 60) / 30 if i % 60 < 30 else 2 - (i % 60) / 30) + i % 7 for i in range(n)]
    return bars(n, spot=prices, fut=prices, rate='0.0003')


def test_both_analyses_must_agree():
    assert [agreed(1, .4), agreed(1, .6), agreed(-1, .6), agreed(-1, .4), agreed(1, .5)] == [1, 0, -1, 0, 0]


def test_account_model_matches_the_frozen_trend_strategy():
    data = [b for b in bars(60, spot=[100 + i for i in range(60)], fut=[100 + i for i in range(60)], rate='0.001')]
    trend = simulate_momentum(data, cfg(TREND), 'h')
    geo = simulate_georisk(attach_risk(data, Fixed(0.1), 14400), cfg(GEO), 'h')
    for key in ('final_equity', 'fees', 'funding_income', 'max_drawdown', 'trade_count'):
        assert geo[key] == trend[key]
    assert simulate_georisk(attach_risk(data, Fixed(0.9), 14400), cfg(GEO), 'h')['trade_count'] == 0


def test_fast_replay_matches_the_exact_simulator():
    data = attach_risk(wave(), Fixed(lambda day: 0.2 if day.day % 5 < 3 else 0.8), 14400)
    exact = run_walk_forward(data, cfg(GEO), 'h', folds=3)
    result = luck_check(data, cfg(GEO), folds=3, margin=5)
    assert any(f['strategy']['trade_count'] for f in exact['folds'])
    assert result['real'] == pytest.approx(float(exact['summary']['mean_return']), abs=1e-9)
    assert 0 <= result['beaten'] <= 1


def test_risk_score_uses_only_published_values(tmp_path):
    days = [date(2024, 1, 1) + timedelta(days=i) for i in range(500)]
    series = {'GPRD': {d: float(i % 50) for i, d in enumerate(days)}}
    decision = days[450]
    before = RiskIndex(series, 'geo').score(decision)
    changed = {'GPRD': {d: v if d <= decision - timedelta(days=LAGS['GPRD']) else 1e9 for d, v in series['GPRD'].items()}}
    assert RiskIndex(changed, 'geo').score(decision) == before
    path = tmp_path / 'r.csv'
    path.write_bytes(to_csv(series))
    assert load(path)[0] == series
    with pytest.raises(ValueError, match='cover'):
        RiskIndex(series, 'geo').score(days[-1] + timedelta(days=30))
    with pytest.raises(ValueError, match='cover'):
        RiskIndex(series, 'geo').score(days[100])


def test_rising_series_scores_high():
    days = [date(2024, 1, 1) + timedelta(days=i) for i in range(500)]
    assert RiskIndex({'GPRD': {d: float(i) for i, d in enumerate(days)}}, 'geo').score(days[-1]) == 1.0


def test_failed_series_keeps_its_cached_copy(tmp_path):
    cache, day = tmp_path / 'risk.csv', date(2024, 1, 1)
    assert fetch(cache, lambda name: {day: 1.0})['GPRD'] == {day: 1.0}

    def partly(name):
        if name == 'GPRD':
            raise TimeoutError('timed out')
        return {day: 2.0}

    again = fetch(cache, partly)
    assert again['GPRD'] == {day: 1.0} and again['VIXCLS'] == {day: 2.0}
    with pytest.raises(TimeoutError):
        fetch(tmp_path / 'none.csv', partly)
