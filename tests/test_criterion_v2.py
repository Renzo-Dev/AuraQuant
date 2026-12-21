import json
from decimal import Decimal as D

import pytest

from auraquant.registry import DEFAULT_CRITERION, DEFAULT_CRITERION_V2, RegistryError, validate_criterion
from auraquant.research_evaluation import benchmark, drawdown_matched_benchmark
from test_registry import config, env, hypothesis  # noqa: F401  (env is a fixture)
from test_research_evaluation import bars, cfg

PRICES = [100, 120, 90, 110, 130]  # full hold: peak 1200-ish then -25% move


def test_matched_benchmark_hits_target_drawdown_from_below():
    full = D(benchmark(bars(PRICES), cfg())['max_drawdown'])
    target = full / 3
    matched = drawdown_matched_benchmark(bars(PRICES), cfg(), target)
    assert matched['policy'] == 'drawdown_matched_buy_and_hold'
    assert D(matched['max_drawdown']) <= target
    assert D(matched['max_drawdown']) > target * D('0.95')
    assert D('0') < D(matched['allocation_fraction']) < 1


def test_matched_benchmark_bounds():
    full = benchmark(bars(PRICES), cfg())
    loose = drawdown_matched_benchmark(bars(PRICES), cfg(), D(full['max_drawdown']) + 1)
    assert loose['allocation_fraction'] == '1' and loose['total_return'] == full['total_return']
    cash = drawdown_matched_benchmark(bars(PRICES), cfg(), D(0))
    assert cash['allocation_fraction'] == '0' and D(cash['total_return']) == 0
    assert drawdown_matched_benchmark(bars(PRICES), cfg(), D('0.05')) == \
        drawdown_matched_benchmark(bars(PRICES), cfg(), D('0.05'))


def test_v2_criterion_validation():
    assert validate_criterion(dict(DEFAULT_CRITERION_V2)) == DEFAULT_CRITERION_V2
    for bad in (dict(DEFAULT_CRITERION_V2, min_folds_beating_matched_benchmark=3),
                dict(DEFAULT_CRITERION_V2, mean_return_minus_matched_above='-0.001'),
                dict(DEFAULT_CRITERION_V2, version=3),
                dict(DEFAULT_CRITERION, version=2)):
        with pytest.raises(RegistryError):
            validate_criterion(bad)


def test_policy_switch_is_recorded_and_one_way(env):  # noqa: F811
    reg = env['reg']
    reg.add_hypothesis(env['file']('h1.json', hypothesis()))
    with pytest.raises(RegistryError, match='version 1'):
        reg.add_hypothesis(env['file']('h2.json', hypothesis(id='H-002', criterion=dict(DEFAULT_CRITERION_V2))))
    with pytest.raises(RegistryError, match='reason'):
        reg.set_policy(2, ' ')
    record = reg.set_policy(2, 'drawdown-matched comparison')
    assert record['criterion_version'] == 2 and record['previous_version'] == 1
    with pytest.raises(RegistryError, match='version 2'):
        reg.add_hypothesis(env['file']('h3.json', hypothesis(id='H-003')))
    reg.add_hypothesis(env['file']('h4.json', hypothesis(id='H-004', criterion=dict(DEFAULT_CRITERION_V2))))
    for version in (1, 2):
        with pytest.raises(RegistryError, match='only move forward'):
            reg.set_policy(version, 'back')
    # v1 hypotheses registered earlier still run under their own criterion
    cfg_path = env['file']('c.json', config())
    assert 'folds_beating_capped_benchmark' in reg.run('H-001', cfg_path, env['dev'])['evaluation']
    v2 = reg.run('H-004', cfg_path, env['dev'])['evaluation']
    assert len(v2['matched_benchmarks']) == 5
    for fold in v2['matched_benchmarks']:
        assert D(fold['max_drawdown']) <= D(fold['target_drawdown'])
    assert 'policy 2' in reg.status()
    reg.verify()
