import json
from decimal import Decimal as D

import pytest

from auraquant.registry import DEFAULT_CRITERION_V2, DEFAULT_CRITERION_V3, RegistryError, validate_criterion
from auraquant.research_evaluation import rebalanced_matched_benchmark
from test_registry import config, env, hypothesis  # noqa: F401
from test_vol_target import cfg as vol_cfg, hourly, wave


def test_rebalanced_benchmark_respects_target_and_bounds():
    bars = hourly(wave(24 * 6))
    history, test = bars[:3], bars[3:]
    matched = rebalanced_matched_benchmark(test, vol_cfg(), D('0.01'), history=history)
    assert matched['policy'] == 'drawdown_matched_constant_weight_rebalanced'
    assert D(matched['max_drawdown']) <= D('0.01')
    assert 0 < D(matched['weight']) < 1
    assert matched == rebalanced_matched_benchmark(test, vol_cfg(), D('0.01'), history=history)
    cash = rebalanced_matched_benchmark(test, vol_cfg(), D(0), history=history)
    assert cash['weight'] == '0' and D(cash['total_return']) == 0
    full = rebalanced_matched_benchmark(test, vol_cfg(), D(1), history=history)
    assert full['weight'] == '1'


def test_v3_validation():
    assert validate_criterion(dict(DEFAULT_CRITERION_V3)) == DEFAULT_CRITERION_V3
    for bad in (dict(DEFAULT_CRITERION_V3, min_folds_beating_rebalanced_benchmark=3),
                dict(DEFAULT_CRITERION_V3, min_worst_fold_return='-0.1'),
                dict(DEFAULT_CRITERION_V2, version=3)):
        with pytest.raises(RegistryError):
            validate_criterion(bad)


def test_v3_run_and_constant_weight_cannot_beat_itself(env):  # noqa: F811
    reg = env['reg']
    reg.set_policy(2, 'v2')
    reg.set_policy(3, 'rebalanced control')
    reg.add_hypothesis(env['file']('h.json', hypothesis(criterion=dict(DEFAULT_CRITERION_V3))))
    with pytest.raises(RegistryError, match='version 3'):
        reg.add_hypothesis(env['file']('h2.json', hypothesis(id='H-002', criterion=dict(DEFAULT_CRITERION_V2))))
    sma = reg.run('H-001', env['file']('c.json', config()), env['dev'])['evaluation']
    assert sma['criterion_version'] == 3 and len(sma['matched_benchmarks']) == 5
    for fold in sma['matched_benchmarks']:
        assert D(fold['max_drawdown']) <= D(fold['target_drawdown'])
    constant = dict(strategy='vol_target', symbol='SYNTH', timeframe_seconds=3600, initial_cash='1000',
                    fee_bps='0', slippage_bps='0', quantity_step='0.1', max_position_fraction='0.5',
                    vol_window=2, target_volatility='1000000', rebalance_band='0.2')
    same = reg.run('H-001', env['file']('k.json', constant), env['dev'])['evaluation']
    assert same['folds_beating_rebalanced_benchmark'] == 0
    assert not same['passed']
