import io
import json
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse

import pytest

from auraquant.data import load_binance_klines, load_binance_klines_range

ROW = [1767225600000, "100", "102", "99", "101", "10"]


@pytest.fixture(autouse=True)
def fixed_clock_and_sleep(monkeypatch):
    monkeypatch.setattr("auraquant.data._utc_now_ms", lambda: 2_000_000_000_000)
    sleeps = []
    monkeypatch.setattr("auraquant.data._sleep", sleeps.append)
    return sleeps


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.body


def scripted(monkeypatch, outcomes):
    """Replay outcomes in order: bytes are responses, exceptions are raised."""
    requests = []

    def fake_urlopen(request, timeout):
        requests.append(request.full_url)
        outcome = outcomes[len(requests) - 1]
        if isinstance(outcome, BaseException):
            raise outcome
        return FakeResponse(outcome)

    monkeypatch.setattr("auraquant.data.urlopen", fake_urlopen)
    return requests


def http_error(code):
    return HTTPError("https://x", code, "error", {}, io.BytesIO(b""))


def hosts(urls):
    return [urlparse(url).hostname for url in urls]


def test_timeout_falls_back_to_mirror_with_identical_query(monkeypatch, fixed_clock_and_sleep):
    requests = scripted(monkeypatch, [URLError(TimeoutError("timed out")), json.dumps([ROW]).encode()])
    candles = load_binance_klines("BTCUSDT", "4h", 1)
    assert len(candles) == 1
    assert hosts(requests) == ["api.binance.com", "data-api.binance.vision"]
    assert urlparse(requests[0]).query == urlparse(requests[1]).query
    assert urlparse(requests[1]).path == "/api/v3/klines"
    assert fixed_clock_and_sleep == [0.5]


@pytest.mark.parametrize("error", [http_error(503), http_error(429), TimeoutError("read"), ConnectionResetError()])
def test_transient_errors_are_retried(monkeypatch, error):
    requests = scripted(monkeypatch, [error, json.dumps([ROW]).encode()])
    assert len(load_binance_klines("BTCUSDT", "4h", 1)) == 1
    assert len(requests) == 2


@pytest.mark.parametrize("code", [400, 403, 404])
def test_client_errors_fail_without_retry(monkeypatch, fixed_clock_and_sleep, code):
    requests = scripted(monkeypatch, [http_error(code)])
    with pytest.raises(HTTPError):
        load_binance_klines("BTCUSDT", "4h", 1)
    assert len(requests) == 1
    assert fixed_clock_and_sleep == []


def test_malformed_payload_is_not_retried(monkeypatch):
    requests = scripted(monkeypatch, [b"not json"])
    with pytest.raises(ValueError):
        load_binance_klines("BTCUSDT", "4h", 1)
    assert len(requests) == 1


def test_attempts_are_bounded_and_last_error_surfaces(monkeypatch, fixed_clock_and_sleep):
    requests = scripted(monkeypatch, [URLError("down")] * 3 + [URLError("final")])
    with pytest.raises(URLError, match="final"):
        load_binance_klines("BTCUSDT", "4h", 1)
    assert hosts(requests) == ["api.binance.com", "data-api.binance.vision"] * 2
    assert fixed_clock_and_sleep == [0.5, 1.0, 2.0]


def test_range_page_retry_keeps_cursor(monkeypatch):
    start = datetime(2020, 1, 1, tzinfo=timezone.utc)
    step = timedelta(hours=4)
    page = [[int((start + step * i).timestamp() * 1000), "100", "102", "99", "101", "10"] for i in range(2)]
    requests = scripted(monkeypatch, [URLError("blip"), json.dumps(page).encode()])
    candles = load_binance_klines_range("BTCUSDT", "4h", start, start + step * 2)
    assert len(candles) == 2
    queries = [parse_qs(urlparse(url).query) for url in requests]
    assert queries[0] == queries[1]
