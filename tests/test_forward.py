import json
from datetime import timedelta
from decimal import Decimal as D

import pytest

from auraquant import forward
from auraquant.carry import simulate_carry
from auraquant.registry import RegistryError
from test_carry import START, STEP, BASE, bars, cfg, run

DAY = timedelta(days=1)


def config_file(tmp_path, **changes):
    path = tmp_path / 'c.json'
    path.write_text(json.dumps(dict(BASE, **changes)))
    return path


def loader(data):
    def load(symbol, start, end):
        return [b for b in data if start <= b.open_time < end]
    return load


def test_decisions_are_reported_without_changing_the_report():
    data, seen = bars(18), []
    plain = run(data)
    assert simulate_carry(data[1:], cfg(), 'h', history=data[:1], decisions=seen) == plain
    assert seen[0] == (START + DAY, 'ENTER') and seen[1] == (START + 2 * DAY, 'HOLD')


def test_tick_records_decisions_once_and_flags_late_ones(tmp_path):
    root, data = tmp_path / 'shadow', bars(24, rate='0.001')
    forward.init(root, [config_file(tmp_path)], start=START + DAY)
    first = forward.tick(root, now=START + 2 * DAY + timedelta(minutes=5), load=loader(data))
    assert [(d['action'], d['late']) for d in first[0]['decisions']] == [('ENTER', False)]
    assert forward.tick(root, now=START + 2 * DAY + timedelta(minutes=9), load=loader(data)) == []
    later = forward.tick(root, now=START + 4 * DAY + timedelta(hours=1), load=loader(data))
    assert [(d['action'], d['late']) for d in later[0]['decisions']] == [('HOLD', True), ('HOLD', False)]
    assert D(later[0]['funding_income']) > 0
    assert 'records 2' in forward.status(root)


def test_config_change_and_edited_log_fail_closed(tmp_path):
    root, data = tmp_path / 'shadow', bars(24)
    path = config_file(tmp_path)
    forward.init(root, [path], start=START + DAY)
    with pytest.raises(RegistryError, match='already'):
        forward.init(root, [path], start=START + DAY)
    forward.tick(root, now=START + 2 * DAY, load=loader(data))
    log = root / 'log.jsonl'
    log.write_text(log.read_text().replace('ENTER', 'EXIT'))
    with pytest.raises(RegistryError, match='chain'):
        forward.status(root)


def test_tick_before_first_bar_and_failed_symbol(tmp_path):
    root = tmp_path / 'shadow'
    forward.init(root, [config_file(tmp_path)], start=START + DAY)
    assert forward.tick(root, now=START + DAY, load=loader([])) == []

    def broken(*_):
        raise TimeoutError('timed out')

    with pytest.raises(RegistryError, match='timed out'):
        forward.tick(root, now=START + 2 * DAY, load=broken)
