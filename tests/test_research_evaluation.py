from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D, localcontext

import pytest

from auraquant.domain import Candle
from auraquant.research import Config, CONTEXT
from auraquant.research_engine import simulate


def cfg(**changes):
    base = Config('SYNTHETIC', 3600, D('1000'), 2, 3, D('0'), D('0'), D('.01'), D('.5'), D('.1'), D('.1'))
    return replace(base, **changes)


def bars(prices):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return [Candle(start + timedelta(hours=i), *([D(str(p))]*4), D('1')) for i, p in enumerate(prices)]


def test_indicator_history_never_submits_warmup_order():
    data = bars([3,2,1,4,5,6])
    with localcontext(CONTEXT):
        report = simulate(data[4:], cfg(), 'digest', history=data[:4])
    assert report['fills'] == []
    assert D(report['cash']) == 1000
    assert len(report['equity_curve']) == 2


def test_first_test_close_can_cross_using_warmup():
    data = bars([3,2,1,4,5,6])
    with localcontext(CONTEXT):
        report = simulate(data[3:], cfg(), 'digest', history=data[:3])
    assert len(report['fills']) == 1
    assert report['fills'][0]['timestamp'] == data[4].open_time.isoformat()
    assert D(report['quantity']) == 20


def test_benchmark_fee_accounting_and_no_exit_fee():
    from auraquant.research_evaluation import benchmark
    result = benchmark(bars([100,110]), cfg(fee_bps=D('100'), quantity_step=D('1')))
    assert D(result['quantity']) == 9
    assert D(result['cash']) == 91
    assert D(result['fees']) == 9
    assert D(result['final_equity']) == 1081
    assert D(result['total_return']) == D('.081')


def test_benchmark_zero_quantity_and_rounding_safety():
    from auraquant.research_evaluation import benchmark
    result = benchmark(bars([100,110]), cfg(quantity_step=D('10000')))
    assert D(result['final_equity']) == 1000
    assert result['rejection'] == 'BELOW_QUANTITY_STEP'
    result = benchmark(bars([95,96]), cfg(fee_bps=D('98'), quantity_step=D('1e-26')))
    assert D(result['cash']) >= 0


def test_partition_covers_tail_with_fresh_accounts():
    from auraquant.research_evaluation import run_walk_forward
    data = bars([3,2,1,4,5,6,2,1,4,5,2,3])
    result = run_walk_forward(data, cfg(), 'full-hash', folds=4)
    assert [f['test_count'] for f in result['folds']] == [3,2,2,2]
    assert [f['test_start'] for f in result['folds']] == [data[i].open_time.isoformat() for i in [3,6,8,10]]
    assert result['folds'][-1]['test_end'] == data[-1].open_time.isoformat()
    assert result['data_hash_scope'] == 'full_input_csv'
    assert result['summary']['positive_folds'] == 1
    # Only first fold enters: 20 units at 5, marked at 6 => 2% return.
    assert D(result['summary']['mean_return']) == D('.005')
    assert D(result['summary']['median_return']) == 0
    assert D(result['summary']['worst_return']) == 0
    for fold in result['folds']:
        report = fold['strategy']
        assert report['config']['initial_cash'] == '1000'
        assert all(fill['timestamp'] > fold['test_start'] for fill in report['fills'])
        assert len(report['equity_curve']) == fold['test_count']


@pytest.mark.parametrize('folds', [True,1,0,-1,5,1.5])
def test_invalid_fold_counts(folds):
    from auraquant.research_evaluation import run_walk_forward
    with pytest.raises(ValueError):
        run_walk_forward(bars([3,2,1,4,5,6,7]), cfg(), 'hash', folds=folds)


def test_evaluation_is_causal_and_context_independent():
    from auraquant.research_evaluation import run_walk_forward
    data = bars([3,2,1,4,5,6,2,1,4,5,2,3])
    original = run_walk_forward(data, cfg(), 'hash', folds=3)
    changed = data[:-1] + [replace(data[-1], high=D('999'), close=D('999'))]
    assert run_walk_forward(changed, cfg(), 'hash', folds=3)['folds'][0] == original['folds'][0]
    with localcontext() as context:
        context.prec = 6
        assert run_walk_forward(data, cfg(), 'hash', folds=3) == original


def test_strict_walk_forward_cli_reproducibility_and_errors(tmp_path):
    import json
    from dataclasses import asdict
    from auraquant.cli import main
    data = bars([3,2,1,4,5,6,2,1,4,5,2,3,4,5,6])
    source = tmp_path/'candles.csv'
    source.write_text('timestamp,open,high,low,close,volume\n' + ''.join(f'{b.open_time.isoformat()},{b.open},{b.high},{b.low},{b.close},{b.volume}\n' for b in data))
    config_path = tmp_path/'config.json'
    from auraquant.research import config_to_dict
    config_path.write_text(json.dumps(config_to_dict(cfg())))
    args = ['walk-forward','--data',str(source),'--config',str(config_path),'--folds','3']
    a, b = tmp_path/'a.json', tmp_path/'b.json'
    assert main(args + ['--output', str(a)]) == 0
    assert main(args + ['--output', str(b)]) == 0
    before = a.read_bytes()
    assert before == b.read_bytes()
    assert json.loads(before)['report_type'] == 'strict_walk_forward'
    assert main(args + ['--output', str(a)]) == 2
    assert a.read_bytes() == before
    input_before = source.read_bytes()
    assert main(args + ['--output',str(source)]) == 2
    assert source.read_bytes() == input_before
    assert main(args + ['--fast-window=1']) == 2
    assert main(args[:-1] + ['99', '--output', str(tmp_path/'invalid.json')]) == 2
    assert not (tmp_path/'invalid.json').exists()
    assert main(['walk-forward','--config',str(config_path)]) == 2


def test_capped_benchmark_invests_only_max_position_fraction():
    from auraquant.research_evaluation import benchmark
    config = cfg(fee_bps=D('100'), quantity_step=D('1'), max_position_fraction=D('.5'))
    result = benchmark(bars([100,110]), config, allocation=config.max_position_fraction)
    # budget 500 / (100 * 1.01) = 4.95 -> 4 units, fee 4, cost 404
    assert result['policy'] == 'exposure_capped_buy_and_hold'
    assert result['allocation_fraction'] == '0.5'
    assert D(result['quantity']) == 4
    assert D(result['cash']) == 596
    assert D(result['final_equity']) == 1036
    assert D(result['total_return']) == D('.036')
    full = benchmark(bars([100,110]), config)
    assert full['policy'] == 'fully_invested_buy_and_hold'
    assert full['allocation_fraction'] == '1'


def test_walk_forward_reports_capped_benchmark():
    from auraquant.research_evaluation import run_walk_forward
    data = bars([3,2,1,4,5,6,2,1,4,5,2,3])
    result = run_walk_forward(data, cfg(), 'hash', folds=3)
    assert result['schema_version'] == 2
    for fold in result['folds']:
        assert fold['capped_benchmark']['allocation_fraction'] == '0.5'
        assert fold['benchmark']['policy'] == 'fully_invested_buy_and_hold'
    expected = sum(D(f['strategy']['total_return']) > D(f['capped_benchmark']['total_return']) for f in result['folds'])
    assert result['summary']['beating_capped_benchmark_folds'] == expected
