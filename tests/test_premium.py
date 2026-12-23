import io
import json
import zipfile
from datetime import date, datetime, timedelta, timezone

import pytest

from auraquant import premium
from auraquant.dashboard import render

NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)


def packed(close, volume=5e6):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        archive.writestr('x.csv', f'open_time,open,high,low,close,volume,close_time,quote_volume\n1,1,1,1,{close},9,2,{volume}\n')
    return stream.getvalue()


def archive(future, **kw):
    def fetch(url):
        if '/spot/' in url:
            return packed(100)
        return packed(future, **kw) if '_270326' in url else None
    return fetch


@pytest.fixture
def folder(tmp_path):
    (tmp_path / 'feeds').mkdir()
    (tmp_path / 'feeds/journal.jsonl').write_text(json.dumps(dict(source='DFF', key='2026-12-18', value='4.00')) + '\n')
    return tmp_path


def test_deliveries_match_the_contracts_that_existed():
    assert premium.deliveries(date(2026, 12, 23)) == [date(2026, 12, 25), date(2027, 3, 26), date(2027, 6, 25)]
    assert premium.deliveries(date(2021, 9, 24), 2) == [date(2021, 12, 31), date(2022, 3, 25)]


def test_announces_once_when_the_premium_becomes_large(folder):
    sent = []
    for later, future in enumerate((101, 106, 106, 101, 106)):
        assert premium.update(folder, sent.append, NOW + timedelta(days=later), archive(future)) == 'computed'
    assert len(sent) == 2 and 'BTCUSDT' in sent[0] and '2027-03-26' in sent[0]
    assert premium.update(folder, sent.append, NOW + timedelta(days=4), None) == 'already computed today'


def test_yield_is_on_all_the_money_after_costs(folder):
    row = premium.collect(NOW.date(), 0.04, archive(104))[0]
    assert row['days'] == 93
    assert row['gain'] == pytest.approx(2 / 3 * (0.04 - 0.005))
    assert row['yearly'] == pytest.approx(row['gain'] * 365 / 93) and row['large']


def test_unpublished_day_and_network_failure_write_nothing(folder):
    assert premium.update(folder, print, NOW, lambda url: None) == 'yesterday is not published yet'

    def broken(url):
        raise OSError('timed out')
    with pytest.raises(OSError):
        premium.update(folder, print, NOW, broken)
    assert not (folder / 'premium.json').exists()


def test_thin_contracts_are_left_out(folder):
    assert premium.collect(NOW.date(), 0.04, archive(110, volume=1000)) == []


def test_dashboard_shows_the_table_and_warns_when_old(folder):
    premium.update(folder, lambda text: None, NOW, archive(106))
    page = lambda now: render(folder / 'none', [], [], [], now, folder / 'none', folder / 'premium.json')
    assert '2027-03-26' in page(NOW) and 'большая' in page(NOW) and 'устарели' not in page(NOW)
    assert 'устарели' in page(NOW + timedelta(days=5))
