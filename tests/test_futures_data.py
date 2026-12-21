import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from urllib.parse import parse_qs, urlparse

import pytest

from auraquant.futures_data import load_funding_csv, load_funding_range, write_funding_csv
from auraquant.data import load_binance_klines_range

START = datetime(2024, 1, 1, tzinfo=timezone.utc)
EIGHT = 28_800_000


class Response:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr('auraquant.data._sleep', lambda _s: None)
    monkeypatch.setattr('auraquant.data._utc_now_ms', lambda: 2_000_000_000_000)


def serve(monkeypatch, pages):
    urls = []

    def fake(request, timeout):
        urls.append(request.full_url)
        return Response(pages[len(urls) - 1] if len(urls) <= len(pages) else [])

    monkeypatch.setattr('auraquant.data.urlopen', fake)
    return urls


def event(i, offset=0, rate='0.0001'):
    return {'symbol': 'BTCUSDT', 'fundingTime': int(START.timestamp() * 1000) + i * EIGHT + offset,
            'fundingRate': rate, 'markPrice': '', 'rateType': 'Regular'}


def test_funding_range_normalizes_millisecond_offsets_and_paginates(monkeypatch):
    urls = serve(monkeypatch, [[event(0), event(1, 47)], [event(2, 3)]])
    events = load_funding_range('BTCUSDT', START, START + timedelta(hours=24))
    assert [t for t, _ in events] == [START + timedelta(hours=8 * i) for i in range(3)]
    assert all(urlparse(u).hostname == 'fapi.binance.com' and urlparse(u).path == '/fapi/v1/fundingRate' for u in urls)
    assert parse_qs(urlparse(urls[1]).query)['startTime'] == [str(event(1, 47)['fundingTime'] + 1)]


@pytest.mark.parametrize('rows', [
    [event(0), event(2)],                        # missing payment
    [event(0), event(1, 5000)],                  # far off the 8h grid
    [event(0), event(1, rate='nan')],
    [event(0), dict(event(1), fundingRate=1)],   # not a string
])
def test_funding_range_fails_closed(monkeypatch, rows):
    serve(monkeypatch, [rows])
    with pytest.raises(ValueError):
        load_funding_range('BTCUSDT', START, START + timedelta(hours=24))


def test_funding_range_requires_full_coverage(monkeypatch):
    serve(monkeypatch, [[event(1), event(2)]])
    with pytest.raises(ValueError, match='cover'):
        load_funding_range('BTCUSDT', START, START + timedelta(hours=24))


def test_funding_csv_round_trip_and_validation(tmp_path):
    events = [(START + timedelta(hours=8 * i), D('0.0001') * i) for i in range(3)]
    path = tmp_path / 'f.csv'
    write_funding_csv(path, events)
    loaded, digest = load_funding_csv(path)
    assert loaded == events and len(digest) == 64
    with pytest.raises(FileExistsError):
        write_funding_csv(path, events)
    bad = tmp_path / 'bad.csv'
    bad.write_text('timestamp,funding_rate\n2024-01-01T00:00:00Z,0.1\n2024-01-01T16:00:00Z,0.1\n')
    with pytest.raises(ValueError, match='line 3'):
        load_funding_csv(bad)


def test_futures_klines_use_fapi(monkeypatch):
    step = 4 * 3_600_000
    t0 = int(START.timestamp() * 1000)
    urls = serve(monkeypatch, [[[t0 + i * step, '1', '2', '0.5', '1.5', '9'] for i in range(2)]])
    candles = load_binance_klines_range('BTCUSDT', '4h', START, START + timedelta(hours=8), market='futures')
    assert len(candles) == 2
    assert urlparse(urls[0]).hostname == 'fapi.binance.com' and urlparse(urls[0]).path == '/fapi/v1/klines'
