"""Candle sources and validation for offline research and public market data."""

from __future__ import annotations

import csv
import json
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from .domain import Candle

_BINANCE_KLINES_URL = "https://api.binance.com/api/v3/klines"
# Public market-data mirror operated by Binance; same endpoint paths and payloads.
_BINANCE_FALLBACK_HOSTS = ("api.binance.com", "data-api.binance.vision")
_RETRY_DELAYS = (0.5, 1.0, 2.0)
_RETRYABLE_HTTP = {429, 500, 502, 503, 504}
_sleep = time.sleep
_ALLOWED_INTERVALS = {
    "1s",
    "1m",
    "3m",
    "5m",
    "15m",
    "30m",
    "1h",
    "2h",
    "4h",
    "6h",
    "8h",
    "12h",
    "1d",
    "3d",
    "1w",
    "1M",
}
_REQUIRED_COLUMNS = ("open_time", "open", "high", "low", "close", "volume")
_INTERVAL_SECONDS = {
    "1s": 1,
    "1m": 60,
    "3m": 180,
    "5m": 300,
    "15m": 900,
    "30m": 1800,
    "1h": 3600,
    "2h": 7200,
    "4h": 14400,
    "6h": 21600,
    "8h": 28800,
    "12h": 43200,
    "1d": 86400,
    "3d": 259200,
    "1w": 604800,
}


def _parse_decimal(value: str, field: str) -> Decimal:
    try:
        return Decimal(value)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field} must be a decimal") from exc


def _parse_time(value: str) -> datetime:
    stripped = value.strip()
    try:
        if stripped.isdigit():
            return datetime.fromtimestamp(int(stripped) / 1000, tz=timezone.utc)
        parsed = datetime.fromisoformat(stripped.replace("Z", "+00:00"))
    except (OverflowError, ValueError) as exc:
        raise ValueError("open_time must be ISO-8601 UTC or Unix milliseconds") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("open_time must include a timezone")
    return parsed.astimezone(timezone.utc)


def validate_candles(candles: Sequence[Candle]) -> list[Candle]:
    result = list(candles)
    for previous, current in zip(result, result[1:]):
        if current.open_time <= previous.open_time:
            raise ValueError("candle open_time values must be strictly increasing")
    return result


def load_csv(path: Path) -> list[Candle]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != list(_REQUIRED_COLUMNS):
            raise ValueError(f"CSV header must be: {','.join(_REQUIRED_COLUMNS)}")
        candles: list[Candle] = []
        for row_number, row in enumerate(reader, start=2):
            if None in row:
                raise ValueError(f"invalid candle at CSV row {row_number}: extra columns")
            try:
                candles.append(
                    Candle(
                        open_time=_parse_time(row["open_time"]),
                        open=_parse_decimal(row["open"], "open"),
                        high=_parse_decimal(row["high"], "high"),
                        low=_parse_decimal(row["low"], "low"),
                        close=_parse_decimal(row["close"], "close"),
                        volume=_parse_decimal(row["volume"], "volume"),
                    )
                )
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"invalid candle at CSV row {row_number}: {exc}") from exc
    return validate_candles(candles)


def write_csv(path: Path, candles: Sequence[Candle]) -> None:
    """Write a validated candle set in the replayable CSV format."""
    ordered_candles = validate_candles(candles)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(_REQUIRED_COLUMNS)
        for candle in ordered_candles:
            writer.writerow(
                (
                    candle.open_time.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                    format(candle.open, "f"),
                    format(candle.high, "f"),
                    format(candle.low, "f"),
                    format(candle.close, "f"),
                    format(candle.volume, "f"),
                )
            )


def build_binance_klines_url(
    symbol: str,
    interval: str,
    limit: int,
    *,
    start_time_ms: int | None = None,
    end_time_ms: int | None = None,
) -> str:
    if not symbol or not symbol.isalnum() or symbol != symbol.upper():
        raise ValueError("symbol must be an uppercase market symbol without separators")
    if interval not in _ALLOWED_INTERVALS:
        raise ValueError(f"interval is unsupported: {interval}")
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")
    if start_time_ms is not None and start_time_ms < 0:
        raise ValueError("start_time_ms must be non-negative")
    if end_time_ms is not None and end_time_ms < 0:
        raise ValueError("end_time_ms must be non-negative")
    if start_time_ms is not None and end_time_ms is not None and start_time_ms > end_time_ms:
        raise ValueError("start_time_ms must not be after end_time_ms")
    params: dict[str, str | int] = {"symbol": symbol, "interval": interval, "limit": limit}
    if start_time_ms is not None:
        params["startTime"] = start_time_ms
    if end_time_ms is not None:
        params["endTime"] = end_time_ms
    return f"{_BINANCE_KLINES_URL}?{urlencode(params)}"


def _candle_from_binance_row(row: Sequence[Any]) -> Candle:
    if not isinstance(row, (list, tuple)):
        raise ValueError("Binance kline row must be a list or tuple")
    if len(row) < 6:
        raise ValueError("Binance kline row must contain at least six fields")
    try:
        return Candle(
            open_time=datetime.fromtimestamp(int(row[0]) / 1000, tz=timezone.utc),
            open=_parse_decimal(str(row[1]), "open"),
            high=_parse_decimal(str(row[2]), "high"),
            low=_parse_decimal(str(row[3]), "low"),
            close=_parse_decimal(str(row[4]), "close"),
            volume=_parse_decimal(str(row[5]), "volume"),
        )
    except (IndexError, TypeError, ValueError, OverflowError, KeyError) as exc:
        raise ValueError(f"invalid Binance kline row: {exc}") from exc


def validate_candle_interval(candles: Sequence[Candle], interval: str) -> list[Candle]:
    if interval not in _ALLOWED_INTERVALS:
        raise ValueError(f"interval is unsupported: {interval}")
    if interval == "1M":
        for previous, current in zip(candles, candles[1:]):
            month_delta = (current.open_time.year - previous.open_time.year) * 12
            month_delta += current.open_time.month - previous.open_time.month
            if month_delta != 1:
                raise ValueError(f"candles do not follow the requested {interval} interval")
        return list(candles)
    seconds = _INTERVAL_SECONDS.get(interval)
    assert seconds is not None
    for previous, current in zip(candles, candles[1:]):
        actual = (current.open_time - previous.open_time).total_seconds()
        if actual != seconds:
            raise ValueError(f"candles do not follow the requested {interval} interval")
    return list(candles)


def _is_transient(error: Exception) -> bool:
    if isinstance(error, HTTPError):
        return error.code in _RETRYABLE_HTTP
    return isinstance(error, (URLError, TimeoutError, ConnectionError))


def _fetch_json(url: str, timeout: float, hosts: Sequence[str] = _BINANCE_FALLBACK_HOSTS) -> Any:
    """GET a public JSON endpoint, alternating hosts on transient failures only.

    Client errors and unparseable payloads fail immediately: retrying cannot fix them.
    """
    parts = urlsplit(url)
    attempts = len(_RETRY_DELAYS) + 1
    for attempt in range(attempts):
        host = hosts[attempt % len(hosts)]
        request = Request(urlunsplit(parts._replace(netloc=host)), headers={"Accept": "application/json"})
        try:
            with urlopen(request, timeout=timeout) as response:
                body = response.read()
        except Exception as error:
            if attempt == attempts - 1 or not _is_transient(error):
                raise
            _sleep(_RETRY_DELAYS[attempt])
            continue
        return json.loads(body.decode("utf-8"))
    raise AssertionError("unreachable")


def load_binance_klines(symbol: str, interval: str, limit: int, timeout: float = 10.0) -> list[Candle]:
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")
    observed_at_ms = _utc_now_ms()
    request_limit = min(limit + 1, 1000)
    payload = _fetch_json(build_binance_klines_url(symbol, interval, request_limit), timeout)
    if not isinstance(payload, list):
        raise ValueError("Binance klines response must be a list")
    candles = validate_candles([_candle_from_binance_row(row) for row in payload])
    candles = validate_candle_interval(candles, interval)
    return _completed_candles(candles, interval, observed_at_ms)[-limit:]


def _epoch_milliseconds(value: datetime) -> int:
    utc_value = value.astimezone(timezone.utc)
    delta = utc_value - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return delta.days * 86_400_000 + delta.seconds * 1000 + delta.microseconds // 1000


def _utc_now_ms() -> int:
    return _epoch_milliseconds(datetime.now(timezone.utc))


def _next_candle_open_ms(value: datetime, interval: str) -> int:
    if interval == "1M":
        year = value.year + (value.month // 12)
        month = (value.month % 12) + 1
        next_open = datetime(year, month, 1, tzinfo=timezone.utc)
        return _epoch_milliseconds(next_open)
    seconds = _INTERVAL_SECONDS[interval]
    return _epoch_milliseconds(value) + seconds * 1000


def _completed_candles(candles: Sequence[Candle], interval: str, observed_at_ms: int) -> list[Candle]:
    return [
        candle
        for candle in candles
        if _next_candle_open_ms(candle.open_time, interval) <= observed_at_ms
    ]


def load_binance_klines_range(
    symbol: str,
    interval: str,
    start_time: datetime,
    end_time: datetime,
    timeout: float = 10.0,
    market: str = "spot",
) -> list[Candle]:
    """Load Binance candles with open times in the UTC half-open range [start, end).

    market="futures" reads USDT-M perpetual candles from fapi.binance.com (no mirror exists);
    market="mark" reads the mark price of the same contract (its volume is always zero).
    """
    if market not in {"spot", "futures", "mark"}:
        raise ValueError("market must be spot, futures or mark")
    hosts = _BINANCE_FALLBACK_HOSTS if market == "spot" else ("fapi.binance.com",)
    if start_time.tzinfo is None or start_time.utcoffset() is None:
        raise ValueError("start_time must be timezone-aware")
    if end_time.tzinfo is None or end_time.utcoffset() is None:
        raise ValueError("end_time must be timezone-aware")
    start_utc = start_time.astimezone(timezone.utc)
    end_utc = end_time.astimezone(timezone.utc)
    if end_utc <= start_utc:
        raise ValueError("end_time must be after start_time")

    start_ms = _epoch_milliseconds(start_utc)
    end_ms = _epoch_milliseconds(end_utc)
    if end_utc.microsecond % 1000:
        end_ms += 1
    if end_ms <= start_ms:
        raise ValueError("date range must span at least one millisecond")

    # Validate symbol and interval before issuing any request.
    build_binance_klines_url(symbol, interval, 1000, start_time_ms=start_ms, end_time_ms=end_ms - 1)
    observed_at_ms = _utc_now_ms()
    candles: list[Candle] = []
    cursor_ms = start_ms

    while cursor_ms < end_ms:
        url = build_binance_klines_url(
            symbol,
            interval,
            1000,
            start_time_ms=cursor_ms,
            end_time_ms=end_ms - 1,
        )
        if market != "spot":
            path = "/fapi/v1/klines" if market == "futures" else "/fapi/v1/markPriceKlines"
            url = url.replace("/api/v3/klines", path, 1)
        payload = _fetch_json(url, timeout, hosts)
        if not isinstance(payload, list):
            raise ValueError("Binance klines response must be a list")
        if not payload:
            break

        page = validate_candles([_candle_from_binance_row(row) for row in payload])
        page = validate_candle_interval(page, interval)
        page = [candle for candle in page if start_utc <= candle.open_time < end_utc]
        if not page:
            break
        candles.extend(page)

        next_cursor = _next_candle_open_ms(page[-1].open_time, interval)
        if next_cursor <= cursor_ms:
            raise ValueError("Binance pagination did not advance")
        cursor_ms = next_cursor

    validated = validate_candle_interval(validate_candles(candles), interval)
    return _completed_candles(validated, interval, observed_at_ms)
