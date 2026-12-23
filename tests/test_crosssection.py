import zipfile
from datetime import date, timedelta

import pytest

from auraquant import crosssection as cs
from auraquant.crosssection import Day, by_luck, by_rule, load_panel, replay, summary, universe, weeks

START = date(2024, 1, 1)  # a Monday
FIRST = START + timedelta(days=70)


def panel(count=24, days=100, drift=lambda i: (i - 12) / 5000, funding=lambda i: 0.0):
    result = {}
    for i in range(count):
        price, history = 100.0, {}
        for k in range(days):
            close = price * (1 + drift(i))
            history[START + timedelta(days=k)] = Day(price, close, 1000.0 + i, funding(i))
            price = close
        result[f'C{i:02d}USDT'] = history
    return result


def test_universe_is_ranked_by_past_volume_and_needs_history():
    data = panel(60)
    data['NEWUSDT'] = {FIRST - timedelta(days=k): Day(1, 1, 1e9) for k in range(-5, 30)}
    names = universe(data, FIRST)
    assert len(names) == 50 and names[0] == 'C59USDT' and 'NEWUSDT' not in names


def test_strength_earns_from_persistent_trends_and_ignores_the_future():
    data = panel()
    plan = weeks(data, FIRST, START + timedelta(days=100))
    longs, shorts = by_rule('strength')(plan[0])
    assert 'C23USDT' in longs and 'C00USDT' in shorts
    assert summary(replay(data, plan, by_rule('strength')))['total'] > 0
    for days in data.values():
        for d in days:
            if d >= FIRST:
                days[d] = Day(days[d].open, 1.0, 1e12, 9.0)
    assert weeks(data, FIRST, FIRST + timedelta(days=1))[0].order == plan[0].order


def test_funding_rule_receives_the_difference_minus_costs():
    data = panel(20, drift=lambda i: 0.0, funding=lambda i: 0.001 if i < 10 else -0.001)
    plan = weeks(data, FIRST, FIRST + timedelta(days=7))
    longs, shorts = by_rule('funding')(plan[0])
    assert set(shorts) == {f'C{i:02d}USDT' for i in range(10)} and not set(longs) & set(shorts)
    # 20 positions of 5%, 7 days of 0.1% earned, one entry at 25 bps.
    assert summary(replay(data, plan, by_rule('funding')))['total'] == pytest.approx(1.0 * (7 * 0.001 - 0.0025))


def test_delisted_contract_is_closed_with_a_penalty():
    data = panel(20, drift=lambda i: 0.0)
    gone = FIRST + timedelta(days=2)
    data['C00USDT'] = {d: v for d, v in data['C00USDT'].items() if d <= gone}
    plan = weeks(data, FIRST, FIRST + timedelta(days=7))
    total = summary(replay(data, plan, by_rule('strength')))['total']
    assert total == pytest.approx(-0.0025 - 0.05 * (0.0025 + cs.DELIST_LOSS))


def test_luck_is_reproducible_and_disjoint():
    week = weeks(panel(), FIRST, FIRST + timedelta(days=7))[0]
    longs, shorts = by_luck(7)(week)
    assert (longs, shorts) == by_luck(7)(week) and not set(longs) & set(shorts)


def test_archive_files_after_the_end_are_not_opened(tmp_path):
    def write(name, text):
        with zipfile.ZipFile(tmp_path / name, 'w') as z:
            z.writestr(name.replace('.zip', '.csv'), text)

    write('AAAUSDT-1d-2024-01.zip', 'open_time,open\n1704067200000,1,2,1,1.5,10,1704153599999,15,1,1,1,0\n')
    write('AAAUSDT-fundingRate-2024-01.zip',
          'calc_time,funding_interval_hours,last_funding_rate\n1704067200000,8,0.5\n1704096000000,8,0.001\n1704153600003,8,0.002\n')
    (tmp_path / 'AAAUSDT-1d-2024-02.zip').write_text('sealed')
    data = load_panel(tmp_path, START, date(2024, 2, 1))
    assert data['AAAUSDT'][START].volume == 15 and data['AAAUSDT'][START].funding == pytest.approx(0.003)


def test_evaluate_applies_every_criterion():
    data = panel(funding=lambda i: i * 1e-9)  # the funding rule then buys the falling contracts
    plan = weeks(data, FIRST, START + timedelta(days=100))
    result = cs.evaluate(data, plan, {2024: 0.05}, 1, runs=60)
    assert result['strength']['passed'] and result['strength']['good_years'] == 1
    assert not result['funding']['passed']
