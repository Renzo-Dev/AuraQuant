import json
import re
from datetime import date, datetime, timedelta, timezone

import pytest

from auraquant import live
from auraquant.dashboard import render

NOW = datetime(2026, 12, 23, 9, tzinfo=timezone.utc)
stamp = lambda day: int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp() * 1000)


class Exchange:
    """AAAUSDT breaks out on 22 December; BBBUSDT never does; a share and a dead contract must be ignored."""

    def __init__(self, now):
        self.now, self.asked = now, []

    def __call__(self, path):
        self.asked.append(path)
        if 'exchangeInfo' in path:
            kind = lambda s, u='COIN', state='TRADING': dict(symbol=s, contractType='PERPETUAL', quoteAsset='USDT', status=state, underlyingType=u)
            return dict(symbols=[kind('AAAUSDT'), kind('BBBUSDT'), kind('NEWSTOCKUSDT', 'EQUITY'), kind('OLDUSDT', state='SETTLING')])
        if 'fundingRate' in path:
            return []
        symbol = re.search(r'symbol=(\w+)', path)[1]
        end = re.search(r'endTime=(\d+)', path)
        last = datetime.fromtimestamp(int(end[1]) / 1000, timezone.utc).date() if end else self.now.date()
        rows = []
        for n in range(64, -1, -1):
            day = last - timedelta(days=n)
            close = 110 if symbol == 'AAAUSDT' and day >= date(2026, 12, 22) else 100
            rows.append([stamp(day), 100 if close == 100 or day == date(2026, 12, 22) else 110, close + 1, 99 if day <= date(2026, 12, 22) else close - 1, close, 5, 0, 1e6])
        return rows


def run(folder, now, bybit=lambda: {'AAAUSDT': 110.5}):
    exchange = Exchange(now)
    return live.update(folder, now, exchange, bybit), exchange


def test_a_day_is_written_once_and_never_changed(tmp_path):
    assert run(tmp_path, NOW)[0] == '1 new days, 1 signals'
    book = tmp_path / 'tickets-journal.jsonl'
    first = book.read_text()
    signal, = json.loads(first)['signals']
    assert signal['symbol'] == 'AAAUSDT' and signal['side'] == 1 and signal['open'] == 110
    said, exchange = run(tmp_path, NOW + timedelta(hours=2))
    assert said == '0 new days, 0 signals' and book.read_text() == first
    assert not any('exchangeInfo' in path for path in exchange.asked)
    run(tmp_path, NOW + timedelta(days=3))
    lines = book.read_text().splitlines()
    assert lines[0] + '\n' == first and [json.loads(x)['day'][-2:] for x in lines] == ['23', '24', '25', '26']


def test_only_living_coins_are_watched(tmp_path):
    run(tmp_path, NOW)
    assert sorted(live.view(tmp_path)['coins']) == ['AAAUSDT', 'BBBUSDT']


def test_network_failure_writes_no_day(tmp_path):
    def broken(path):
        raise OSError('timed out')
    with pytest.raises(OSError):
        live.update(tmp_path, NOW, broken)
    assert not (tmp_path / 'tickets-journal.jsonl').exists() and live.view(tmp_path) is None


def page(tmp_path, now=NOW, news=''):
    (tmp_path / 'j').write_text(news)
    return render(tmp_path / 'j', [], [], [], now, tmp_path / 'a', tmp_path / 'b', tmp_path / 'c', live.view(tmp_path), tmp_path)


def test_page_shows_the_trade_and_both_exchanges(tmp_path):
    run(tmp_path, NOW)
    news = json.dumps(dict(source='x', key='1', title='AAA <b>jumps', url='https://n/1', published='2026-12-23T08:00:00Z')) + '\n'
    html = page(tmp_path, news=news)
    assert 'Новых сделок сегодня: 1' in html and 'Покупаем AAA' in html and '110,50' in html
    assert '<b>jumps' not in html
    assert 'Цены за сегодня ещё не пришли' in page(tmp_path, NOW + timedelta(days=1))
    run(tmp_path, NOW, bybit=lambda: {})
    assert 'нет такой монеты' in page(tmp_path)


def test_every_hint_has_its_text(tmp_path):
    run(tmp_path, NOW)
    html = page(tmp_path)
    assert set(re.findall(r'popovertarget="([\w-]+)"', html)) <= set(re.findall(r'popover id="([\w-]+)"', html))
    assert set(re.findall(r'<a href="#([\w-]+)"', html)) == set(re.findall(r'data-page="([\w-]+)"', html))


def test_prices_keep_four_meaningful_digits():
    from auraquant.tradeview import price
    assert [price(x) for x in (48033.77, 66.489, 0.5326, 0.05436, 0.002598, 0.00000412)] == [
        '48\u00a0034', '66,49', '0,5326', '0,05436', '0,002598', '0,000004120']
