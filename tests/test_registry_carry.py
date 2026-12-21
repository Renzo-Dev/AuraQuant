import json
from datetime import timedelta

import pytest

from auraquant.futures_data import write_funding_csv
from auraquant.registry import DEFAULT_CRITERION_V3, RegistryError
from decimal import Decimal as D
from test_registry import HOLDOUT_END, HOLDOUT_START, START, config, env, hypothesis  # noqa: F401

CARRY = dict(strategy='carry', symbol='SYNTH', timeframe_seconds=3600, initial_cash='1000', spot_fee_bps='0',
             futures_fee_bps='0', slippage_bps='0', quantity_step='0.1', margin_fraction='0.5',
             maintenance_margin_rate='0.004', rebalance_band='0.5', funding_window=0, funding_threshold='0')


def funding(path, start, end, rate='0.001'):
    t = start + (-start.hour % 8) * timedelta(hours=1)
    events = []
    while t < end:
        events.append((t, D(rate)))
        t += timedelta(hours=8)
    write_funding_csv(path, events)
    return path


@pytest.fixture
def epoch2(env):  # noqa: F811
    tmp, reg = env['tmp'], env['reg']
    files = dict(futures_development=env['dev'], futures_holdout=env['hold'],
                 funding_development=funding(tmp / 'fd.csv', START, HOLDOUT_START),
                 funding_holdout=funding(tmp / 'fh.csv', HOLDOUT_START, HOLDOUT_END))
    record = reg.new_epoch(**files, restrictions=['no live trading without an exchange-risk decision'])
    reg.set_policy(2, 'v2')
    reg.set_policy(3, 'v3')
    reg.add_hypothesis(env['file']('h.json', hypothesis(criterion=dict(DEFAULT_CRITERION_V3))))
    return dict(env, files=files, record=record, carry=env['file']('carry.json', CARRY))


def test_new_epoch_keeps_spot_seal_and_resets_budget(epoch2):
    reg = epoch2['reg']
    assert epoch2['record']['epoch'] == 2 and epoch2['record']['manifest_file'] == 'manifest-epoch-2.json'
    manifest = json.loads((reg.root / 'manifest-epoch-2.json').read_text())
    first = json.loads(reg.manifest_path.read_text())
    assert manifest['holdout']['sha256'] == first['holdout']['sha256']
    assert manifest['funding']['holdout']['count'] == 3
    assert manifest['restrictions'] == ['no live trading without an exchange-risk decision']
    assert 'epoch 2' in reg.status() and 'reads 0/5' in reg.status()
    reg.verify()
    with pytest.raises(RegistryError, match='manifest'):
        (reg.root / 'manifest-epoch-2.json').write_text('{}')
        reg.verify()


def test_new_epoch_rejects_incomplete_funding(env, tmp_path):  # noqa: F811
    short = funding(tmp_path / 'short.csv', START + timedelta(hours=8), HOLDOUT_START)
    with pytest.raises(RegistryError, match='funding'):
        env['reg'].new_epoch(futures_development=env['dev'], futures_holdout=env['hold'],
                             funding_development=short,
                             funding_holdout=funding(tmp_path / 'fh.csv', HOLDOUT_START, HOLDOUT_END))
    assert len(env['reg'].records()) == 1


def test_carry_run_and_holdout_need_all_sealed_legs(epoch2):
    reg, f = epoch2['reg'], epoch2['files']
    with pytest.raises(RegistryError, match='need --futures'):
        reg.run('H-001', epoch2['carry'], epoch2['dev'])
    with pytest.raises(RegistryError, match='funding'):
        reg.run('H-001', epoch2['carry'], epoch2['dev'], futures=f['futures_development'],
                funding=f['funding_holdout'])
    with pytest.raises(RegistryError, match='only to carry'):
        reg.run('H-001', epoch2['file']('c.json', config()), epoch2['dev'], futures=f['futures_development'],
                funding=f['funding_development'])
    record = reg.run('H-001', epoch2['carry'], epoch2['dev'], futures=f['futures_development'],
                     funding=f['funding_development'])
    report = json.loads((reg.runs / f"{record['report_sha256']}.json").read_text())
    # 40 hourly bars hold one UTC day close (23:00): the entry happens in the last bar of fold 3.
    assert all(f['strategy']['strategy'] == 'carry' for f in report['folds'])
    assert [f['reason'] for f in report['folds'][2]['strategy']['fills']] == ['ENTER', 'ENTER']
    reg.freeze('H-001', epoch2['carry'])
    result = reg.holdout('H-001', epoch2['hold'], futures=f['futures_holdout'], funding=f['funding_holdout'])
    assert result['epoch'] == 2 and result['verdict'] in {'pass', 'fail'}
