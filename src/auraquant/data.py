"""Candle sources and validation for offline research and public market data."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .domain import Candle

_BINANCE_KLINES_URL = "https://api.binance.com/api/v3/klines"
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


def build_binance_klines_url(symbol: str, interval: str, limit: int) -> str:
    if not symbol or not symbol.isalnum() or symbol != symbol.upper():
        raise ValueError("symbol must be an uppercase market symbol without separators")
    if interval not in _ALLOWED_INTERVALS:
        raise ValueError(f"interval is unsupported: {interval}")
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")
    return f"{_BINANCE_KLINES_URL}?{urlencode({'symbol': symbol, 'interval': interval, 'limit': limit})}"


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


def load_binance_klines(symbol: str, interval: str, limit: int, timeout: float = 10.0) -> list[Candle]:
    request = Request(build_binance_klines_url(symbol, interval, limit), headers={"Accept": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, list):
        raise ValueError("Binance klines response must be a list")
    candles = validate_candles([_candle_from_binance_row(row) for row in payload])
    return validate_candle_interval(candles, interval)
