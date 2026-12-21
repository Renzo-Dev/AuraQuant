"""USDT-M perpetual funding history: public download and strict CSV storage."""

from __future__ import annotations

import csv
import hashlib
import io
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlencode

from .data import _epoch_milliseconds, _fetch_json

FUNDING_INTERVAL = timedelta(hours=8)
_INTERVAL_MS = 28_800_000
_MAX_OFFSET_MS = 1000  # Binance stamps payments a few ms after the 8h boundary
HEADER = ['timestamp', 'funding_rate']


def _rate(value: object) -> Decimal:
    if not isinstance(value, str):
        raise ValueError('funding rate must be a string')
    try:
        rate = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError('invalid funding rate') from exc
    if not rate.is_finite():
        raise ValueError('funding rate must be finite')
    return rate


def _check_spacing(events: list[tuple[datetime, Decimal]]) -> None:
    for (a, _), (b, _) in zip(events, events[1:]):
        if b - a != FUNDING_INTERVAL:
            raise ValueError(f'funding payments must be every 8 hours: {a.isoformat()} -> {b.isoformat()}')


def load_funding_range(symbol: str, start: datetime, end: datetime, timeout: float = 10.0) -> list[tuple[datetime, Decimal]]:
    """Funding payments with times in [start, end), normalized to the 8h grid, complete or failing."""
    start_ms, end_ms = _epoch_milliseconds(start), _epoch_milliseconds(end)
    if start_ms % _INTERVAL_MS or end_ms % _INTERVAL_MS or end_ms <= start_ms:
        raise ValueError('funding range must start and end on 8h boundaries')
    events, cursor = [], start_ms
    while cursor < end_ms:
        query = urlencode({'symbol': symbol, 'startTime': cursor, 'endTime': end_ms - 1, 'limit': 1000})
        page = _fetch_json(f'https://fapi.binance.com/fapi/v1/fundingRate?{query}', timeout, ('fapi.binance.com',))
        if not isinstance(page, list):
            raise ValueError('funding response must be a list')
        if not page:
            break
        for row in page:
            if not isinstance(row, dict) or type(row.get('fundingTime')) is not int:
                raise ValueError('malformed funding row')
            offset = row['fundingTime'] % _INTERVAL_MS
            if offset >= _MAX_OFFSET_MS:
                raise ValueError(f"funding time {row['fundingTime']} is off the 8h grid")
            stamp = datetime.fromtimestamp((row['fundingTime'] - offset) / 1000, timezone.utc)
            if start <= stamp < end:
                events.append((stamp, _rate(row.get('fundingRate'))))
        cursor = page[-1]['fundingTime'] + 1
    _check_spacing(events)
    expected = (end_ms - start_ms) // _INTERVAL_MS
    if len(events) != expected or events[0][0] != start:
        raise ValueError(f'funding history does not cover the range: {len(events)} of {expected} payments')
    return events


def funding_csv_bytes(events: list[tuple[datetime, Decimal]]) -> bytes:
    rows = ['timestamp,funding_rate']
    rows += [f"{t.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')},{format(r, 'f')}" for t, r in events]
    return ('\n'.join(rows) + '\n').encode()


def write_funding_csv(path: Path, events: list[tuple[datetime, Decimal]]) -> None:
    with path.open('xb') as stream:
        stream.write(funding_csv_bytes(events))


def load_funding_csv(path: Path) -> tuple[list[tuple[datetime, Decimal]], str]:
    raw = path.read_bytes()
    reader = csv.reader(io.StringIO(raw.decode('utf-8')), strict=True)
    if next(reader, None) != HEADER:
        raise ValueError('funding CSV line 1: invalid header')
    events = []
    for row in reader:
        try:
            if len(row) != 2:
                raise ValueError('expected two fields')
            stamp = datetime.fromisoformat(row[0].replace('Z', '+00:00'))
            if stamp.tzinfo is None:
                raise ValueError('timestamp must include timezone')
            events.append((stamp.astimezone(timezone.utc), _rate(row[1])))
            _check_spacing(events[-2:])
        except (ValueError, csv.Error) as exc:
            raise ValueError(f'funding CSV line {reader.line_num}: {exc}') from exc
    if not events:
        raise ValueError('funding CSV contains no payments')
    return events, hashlib.sha256(raw).hexdigest()
