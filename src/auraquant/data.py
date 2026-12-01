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
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"invalid Binance kline row: {exc}") from exc


def load_binance_klines(symbol: str, interval: str, limit: int, timeout: float = 10.0) -> list[Candle]:
    request = Request(build_binance_klines_url(symbol, interval, limit), headers={"Accept": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, list):
        raise ValueError("Binance klines response must be a list")
    return validate_candles([_candle_from_binance_row(row) for row in payload])
