import json
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import parse_qs, urlparse
from urllib.request import Request

import pytest

from auraquant.data import build_binance_klines_url, load_binance_klines, load_csv, validate_candles
from auraquant.domain import Candle


def test_loads_documented_csv_fixture() -> None:
    from pathlib import Path

    candles = load_csv(Path("tests/fixtures/btcusdt-4h.csv"))
    assert len(candles) == 3
    assert candles[0].open_time == datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert candles[1].close == Decimal("103")


def test_parses_unix_millisecond_timestamps(tmp_path) -> None:
    from pathlib import Path

    csv_path = tmp_path / "candles.csv"
    csv_path.write_text(
        "open_time,open,high,low,close,volume\n"
        "1767225600000,100,102,99,101,10\n",
        encoding="utf-8",
    )
    candles = load_csv(Path(csv_path))
    assert candles[0].open_time == datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_rejects_duplicate_timestamps(valid_candle: Candle) -> None:
    with pytest.raises(ValueError, match="strictly increasing"):
        validate_candles([valid_candle, valid_candle])


def test_rejects_out_of_order_timestamps(valid_candle: Candle) -> None:
    earlier = Candle(
        open_time=datetime(2025, 12, 31, tzinfo=timezone.utc),
        open=Decimal("100"),
        high=Decimal("105"),
        low=Decimal("95"),
        close=Decimal("102"),
        volume=Decimal("10"),
    )
    with pytest.raises(ValueError, match="strictly increasing"):
        validate_candles([valid_candle, earlier])


def test_rejects_malformed_numeric_csv_field(tmp_path) -> None:
    from pathlib import Path

    csv_path = tmp_path / "bad.csv"
    csv_path.write_text(
        "open_time,open,high,low,close,volume\n"
        "2026-01-01T00:00:00Z,not-a-number,102,99,101,10\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="open"):
        load_csv(Path(csv_path))


def test_rejects_extra_csv_columns(tmp_path) -> None:
    from pathlib import Path

    csv_path = tmp_path / "extra-column.csv"
    csv_path.write_text(
        "open_time,open,high,low,close,volume\n"
        "2026-01-01T00:00:00Z,100,102,99,101,10,unexpected\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="extra columns"):
        load_csv(Path(csv_path))


def test_builds_public_binance_klines_url() -> None:
    url = build_binance_klines_url("BTCUSDT", "4h", 100)
    parsed = urlparse(url)
    assert parsed.scheme == "https"
    assert parsed.netloc == "api.binance.com"
    assert parsed.path == "/api/v3/klines"
    assert parse_qs(parsed.query) == {"symbol": ["BTCUSDT"], "interval": ["4h"], "limit": ["100"]}


def test_rejects_invalid_binance_klines_request() -> None:
    with pytest.raises(ValueError, match="symbol"):
        build_binance_klines_url("BTC/USDT", "4h", 10)
    with pytest.raises(ValueError, match="interval"):
        build_binance_klines_url("BTCUSDT", "10m", 10)
    with pytest.raises(ValueError, match="limit"):
        build_binance_klines_url("BTCUSDT", "4h", 0)


def test_public_loader_parses_response_without_private_credentials(monkeypatch) -> None:
    payload = [[1767225600000, "100", "102", "99", "101", "10"]]
    seen = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps(payload).encode("utf-8")

    def fake_urlopen(request: Request, timeout: float):
        seen["request"] = request
        seen["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("auraquant.data.urlopen", fake_urlopen)
    candles = load_binance_klines("BTCUSDT", "4h", 1, timeout=2.5)

    assert len(candles) == 1
    assert candles[0].close == Decimal("101")
    assert seen["timeout"] == 2.5
    assert "api-key" not in {key.lower() for key, _value in seen["request"].header_items()}


def test_public_loader_rejects_malformed_row_shape(monkeypatch) -> None:
    payload = [{"unexpected": "mapping"}]

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps(payload).encode("utf-8")

    monkeypatch.setattr("auraquant.data.urlopen", lambda request, timeout: FakeResponse())
    with pytest.raises(ValueError, match="kline row"):
        load_binance_klines("BTCUSDT", "4h", 1)


@pytest.mark.parametrize("malformed_row", [None, 123])
def test_public_loader_rejects_non_sequence_rows(monkeypatch, malformed_row) -> None:
    payload = [malformed_row]

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps(payload).encode("utf-8")

    monkeypatch.setattr("auraquant.data.urlopen", lambda request, timeout: FakeResponse())
    with pytest.raises(ValueError, match="kline row"):
        load_binance_klines("BTCUSDT", "4h", 1)


def test_public_loader_rejects_rows_with_wrong_interval_spacing(monkeypatch) -> None:
    payload = [
        [1767225600000, "100", "102", "99", "101", "10"],
        [1767232800000, "101", "103", "100", "102", "10"],
    ]

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps(payload).encode("utf-8")

    monkeypatch.setattr("auraquant.data.urlopen", lambda request, timeout: FakeResponse())
    with pytest.raises(ValueError, match="4h interval"):
        load_binance_klines("BTCUSDT", "4h", 2)


def test_public_loader_accepts_contiguous_monthly_spacing(monkeypatch) -> None:
    payload = [
        [1767225600000, "100", "102", "99", "101", "10"],
        [1769904000000, "101", "103", "100", "102", "10"],
    ]

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps(payload).encode("utf-8")

    monkeypatch.setattr("auraquant.data.urlopen", lambda request, timeout: FakeResponse())
    candles = load_binance_klines("BTCUSDT", "1M", 2)

    assert len(candles) == 2


def test_public_loader_rejects_skipped_monthly_spacing(monkeypatch) -> None:
    payload = [
        [1767225600000, "100", "102", "99", "101", "10"],
        [1775001600000, "101", "103", "100", "102", "10"],
    ]

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps(payload).encode("utf-8")

    monkeypatch.setattr("auraquant.data.urlopen", lambda request, timeout: FakeResponse())
    with pytest.raises(ValueError, match="1M interval"):
        load_binance_klines("BTCUSDT", "1M", 2)
