import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from auraquant import registry
from auraquant.registry import DEFAULT_CRITERION, Registry, RegistryError, evaluate

START = datetime(2026, 1, 1, tzinfo=timezone.utc)
HOLDOUT_START = START + timedelta(hours=40)
HOLDOUT_END = HOLDOUT_START + timedelta(hours=20)
PATTERN = [3, 2, 1, 4, 5, 6, 2, 1, 4, 5, 2, 3, 4, 5, 6, 7, 5, 3, 2, 4]


def write_candles(path, start, count):
    lines = ['timestamp,open,high,low,close,volume']
    for i in range(count):
        price = PATTERN[i % len(PATTERN)] + 10
        stamp = (start + timedelta(hours=i)).strftime('%Y-%m-%dT%H:%M:%SZ')
        lines.append(f'{stamp},{price},{price},{price},{price},1')
    path.write_text('\n'.join(lines) + '\n')
    return path


def config(**changes):
    values = {'symbol': 'SYNTH', 'timeframe_seconds': 3600, 'initial_cash': '1000', 'fast_window': 2,
              'slow_window': 3, 'fee_bps': '0', 'slippage_bps': '0', 'risk_fraction': '0.01',
              'max_position_fraction': '0.5', 'stop_fraction': '0.1', 'quantity_step': '0.1'}
    values.update(changes)
    return values


def hypothesis(**changes):
    values = {'id': 'H-001', 'family': 'sma-crossover', 'statement': 'SMA 2/3 beats capped hold',
              'rationale': 'test fixture', 'criterion': dict(DEFAULT_CRITERION)}
    values.update(changes)
    return values


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, '_now', lambda: '2026-12-21T00:00:00Z')
    dev = write_candles(tmp_path / 'dev.csv', START, 40)
    hold = write_candles(tmp_path / 'hold.csv', HOLDOUT_START, 20)
    reg = Registry(tmp_path / 'research')
    reg.init(dev, hold, holdout_start=HOLDOUT_START, holdout_end=HOLDOUT_END, symbol='SYNTH',
             timeframe_seconds=3600, max_reads_total=2)

    def file(name, payload):
        path = tmp_path / name
        path.write_text(json.dumps(payload))
        return path

    return dict(reg=reg, dev=dev, hold=hold, file=file, tmp=tmp_path)


def lines(reg):
    return reg.path.read_bytes().splitlines()


def test_init_records_epoch_and_refuses_second_init(env):
    reg = env['reg']
    manifest = json.loads(reg.manifest_path.read_text())
    assert manifest['holdout']['start'] == '2026-01-02T16:00:00Z'
    assert manifest['development']['end'] == manifest['holdout']['start']
    [epoch] = reg.records()
    assert epoch['type'] == 'epoch' and epoch['prev_sha256'] == '0' * 64
    with pytest.raises(RegistryError, match='already initialized'):
        reg.init(env['dev'], env['hold'], holdout_start=HOLDOUT_START, holdout_end=HOLDOUT_END,
                 symbol='SYNTH', timeframe_seconds=3600)


def test_init_rejects_development_overlapping_holdout(tmp_path):
    dev = write_candles(tmp_path / 'dev.csv', START, 41)
    hold = write_candles(tmp_path / 'hold.csv', HOLDOUT_START, 20)
    with pytest.raises(RegistryError, match='development'):
        Registry(tmp_path / 'r').init(dev, hold, holdout_start=HOLDOUT_START, holdout_end=HOLDOUT_END,
                                      symbol='SYNTH', timeframe_seconds=3600)
    assert not (tmp_path / 'r' / 'manifest.json').exists()


@pytest.mark.parametrize('criterion', [
    dict(DEFAULT_CRITERION, min_folds_beating_capped_benchmark=3),
    dict(DEFAULT_CRITERION, min_worst_fold_return='-0.05'),
    dict(DEFAULT_CRITERION, mean_return_minus_capped_above='-0.01'),
    dict(DEFAULT_CRITERION, of_folds=True),
    dict(DEFAULT_CRITERION, extra=1),
    {k: v for k, v in DEFAULT_CRITERION.items() if k != 'of_folds'},
])
def test_hypothesis_criterion_may_only_tighten(env, criterion):
    with pytest.raises(RegistryError):
        env['reg'].add_hypothesis(env['file']('h.json', hypothesis(criterion=criterion)))
    assert len(env['reg'].records()) == 1


def test_hypothesis_ids_are_unique_and_tighter_criterion_allowed(env):
    reg = env['reg']
    reg.add_hypothesis(env['file']('h.json', hypothesis(criterion=dict(DEFAULT_CRITERION, min_worst_fold_return='0'))))
    with pytest.raises(RegistryError, match='exists'):
        reg.add_hypothesis(env['file']('h.json', hypothesis()))
    with pytest.raises(RegistryError):
        reg.add_hypothesis(env['file']('bad.json', hypothesis(id='X-1')))


def test_run_counts_attempts_and_saves_report(env):
    reg = env['reg']
    reg.add_hypothesis(env['file']('h.json', hypothesis()))
    first = reg.run('H-001', env['file']('c1.json', config()), env['dev'])
    second = reg.run('H-001', env['file']('c2.json', config(fast_window=1)), env['dev'])
    assert (first['attempt_in_family'], second['attempt_in_family']) == (1, 2)
    assert first['config_sha256'] != second['config_sha256']
    report = reg.runs / f"{first['report_sha256']}.json"
    assert json.loads(report.read_text())['report_type'] == 'strict_walk_forward'
    assert isinstance(first['development_criterion_met'], bool)


def test_run_refuses_holdout_or_unknown_inputs_without_recording(env):
    reg = env['reg']
    reg.add_hypothesis(env['file']('h.json', hypothesis()))
    good = env['file']('c.json', config())
    before = reg.path.read_bytes()
    with pytest.raises(RegistryError, match='development'):
        reg.run('H-001', good, env['hold'])
    with pytest.raises(RegistryError, match='symbol'):
        reg.run('H-001', env['file']('o.json', config(symbol='OTHER')), env['dev'])
    with pytest.raises(RegistryError, match='unknown hypothesis'):
        reg.run('H-404', good, env['dev'])
    assert reg.path.read_bytes() == before


def test_freeze_requires_evaluated_config_and_blocks_more_runs(env):
    reg = env['reg']
    reg.add_hypothesis(env['file']('h.json', hypothesis()))
    cfg = env['file']('c.json', config())
    with pytest.raises(RegistryError, match='no development run'):
        reg.freeze('H-001', cfg)
    reg.run('H-001', cfg, env['dev'])
    reg.freeze('H-001', cfg)
    with pytest.raises(RegistryError, match='frozen'):
        reg.run('H-001', cfg, env['dev'])
    with pytest.raises(RegistryError, match='frozen'):
        reg.freeze('H-001', cfg)


def test_holdout_once_per_hypothesis_with_budget(env):
    reg = env['reg']
    cfg = env['file']('c.json', config())
    for hid in ('H-001', 'H-002', 'H-003'):
        reg.add_hypothesis(env['file'](f'{hid}.json', hypothesis(id=hid)))
        reg.run(hid, cfg, env['dev'])
    with pytest.raises(RegistryError, match='not frozen'):
        reg.holdout('H-001', env['hold'])
    for hid in ('H-001', 'H-002', 'H-003'):
        reg.freeze(hid, cfg)
    with pytest.raises(RegistryError, match='holdout'):
        reg.holdout('H-001', env['dev'])
    result = reg.holdout('H-001', env['hold'])
    assert result['verdict'] in {'pass', 'fail'}
    assert result['config'] == config()
    assert (reg.runs / f"{result['report_sha256']}.json").exists()
    with pytest.raises(RegistryError, match='already'):
        reg.holdout('H-001', env['hold'])
    reg.holdout('H-002', env['hold'])
    with pytest.raises(RegistryError, match='budget'):
        reg.holdout('H-003', env['hold'])


def test_tampering_is_detected_and_blocks_writes(env):
    reg = env['reg']
    reg.add_hypothesis(env['file']('h.json', hypothesis()))
    original = reg.path.read_bytes()
    reg.path.write_bytes(original.replace(b'SMA 2/3', b'SMA 9/9'))
    with pytest.raises(RegistryError, match='chain'):
        reg.verify()
    with pytest.raises(RegistryError):
        reg.add_hypothesis(env['file']('h2.json', hypothesis(id='H-002')))
    reg.path.write_bytes(original[:-5])
    with pytest.raises(RegistryError, match='partial'):
        reg.verify()
    reg.path.write_bytes(original)
    reg.verify()
    reg.manifest_path.write_text(reg.manifest_path.read_text().replace('"max_reads_total": 2', '"max_reads_total": 9'))
    with pytest.raises(RegistryError, match='manifest'):
        reg.verify()


def test_evaluate_boundaries():
    def report(strategy, capped):
        folds = [dict(strategy=dict(total_return=str(s)), capped_benchmark=dict(total_return=str(c)))
                 for s, c in zip(strategy, capped)]
        returns = [D(str(s)) for s in strategy]
        return dict(folds=folds, summary=dict(
            worst_return=str(min(returns)), mean_return=str(sum(returns) / len(returns)),
            beating_capped_benchmark_folds=sum(D(str(s)) > D(str(c)) for s, c in zip(strategy, capped))))
    passing = evaluate(report([.05, .04, .03, .02, -.03], [0, 0, 0, 0, 0]), DEFAULT_CRITERION)
    assert passing['passed'] and passing['folds_beating_capped_benchmark'] == 4
    assert not evaluate(report([.05, .04, .03, -.01, -.03], [0] * 5), DEFAULT_CRITERION)['passed']
    assert not evaluate(report([.05, .04, .03, .02, -.031], [0] * 5), DEFAULT_CRITERION)['passed']
    # equal means are not an edge
    assert not evaluate(report([.01] * 5, [0, 0, 0, 0, .05]), DEFAULT_CRITERION)['passed']


def test_cli_status_and_error_exit(env, capsys):
    from auraquant.cli import main
    root = str(env['reg'].root)
    assert main(['research', '--root', root, 'status']) == 0
    assert 'epoch 1' in capsys.readouterr().out
    before = env['reg'].path.read_bytes()
    assert main(['research', '--root', root, 'run', '--id', 'H-404', '--config',
                 str(env['file']('c.json', config())), '--data', str(env['dev'])]) == 2
    assert env['reg'].path.read_bytes() == before
    assert main(['research', '--root', root, 'verify']) == 0
