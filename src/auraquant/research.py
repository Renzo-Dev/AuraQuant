"""Strict, offline research input contracts and report persistence."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Context, Decimal, InvalidOperation, ROUND_HALF_EVEN, localcontext
from pathlib import Path

from .domain import Candle

CONTEXT = Context(prec=28, rounding=ROUND_HALF_EVEN)


@dataclass(frozen=True)
class Config:
    symbol: str
    timeframe_seconds: int
    initial_cash: Decimal
    fast_window: int
    slow_window: int
    fee_bps: Decimal
    slippage_bps: Decimal
    risk_fraction: Decimal
    max_position_fraction: Decimal
    stop_fraction: Decimal
    quantity_step: Decimal
    # Optional: enter only when the signal close is above the SMA of this many closes.
    trend_filter_window: int | None = None


OPTIONAL_KEYS = {'trend_filter_window'}


def config_to_dict(cfg: Config) -> dict:
    """Serialize a config; unset optional keys are omitted so older reports stay byte-identical."""
    return {k: str(v) if isinstance(v, Decimal) else v for k, v in asdict(cfg).items()
            if not (k in OPTIONAL_KEYS and v is None)}


def _decimal(value: object) -> Decimal:
    if not isinstance(value, str):
        raise ValueError('decimal values must be strings')
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError('invalid decimal value') from exc
    if not result.is_finite():
        raise ValueError('decimal values must be finite')
    return result


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate config key: {key}')
        result[key] = value
    return result


def load_config(path: Path) -> Config:
    return parse_config(path.read_text(encoding='utf-8'))


def parse_config(text: str) -> Config:
    values = json.loads(text, object_pairs_hook=_unique_object)
    if isinstance(values, dict) and 'strategy' in values:
        if values['strategy'] == 'carry':
            from .carry import parse_carry

            return parse_carry(values, _decimal)
        if values['strategy'] == 'georisk':
            from .georisk import parse_georisk

            return parse_georisk(values, _decimal)
        if values['strategy'] == 'tsmom':
            from .tsmom import parse_momentum

            return parse_momentum(values, _decimal)
        from .vol_target import parse_vol_target

        return parse_vol_target(values, _decimal)
    required = set(Config.__dataclass_fields__) - OPTIONAL_KEYS
    if not isinstance(values, dict) or not required <= set(values) <= required | OPTIONAL_KEYS:
        raise ValueError('config must contain exactly the documented keys')
    if not isinstance(values['symbol'], str) or not values['symbol'].strip():
        raise ValueError('symbol must be a nonempty string')
    for key in ('timeframe_seconds', 'fast_window', 'slow_window'):
        if type(values[key]) is not int or values[key] <= 0:
            raise ValueError(f'{key} must be a positive integer')
    if values['fast_window'] >= values['slow_window']:
        raise ValueError('fast_window must be less than slow_window')
    if 'trend_filter_window' in values:
        window = values['trend_filter_window']
        if type(window) is not int or window < values['slow_window']:
            raise ValueError('trend_filter_window must be an integer >= slow_window')
    for key in set(values) - {'symbol', 'timeframe_seconds', 'fast_window', 'slow_window'} - OPTIONAL_KEYS:
        values[key] = _decimal(values[key])
    cfg = Config(**values)
    if cfg.initial_cash <= 0 or cfg.quantity_step <= 0:
        raise ValueError('initial_cash and quantity_step must be positive')
    if any(not 0 <= value < 10000 for value in (cfg.fee_bps, cfg.slippage_bps)):
        raise ValueError('fee_bps and slippage_bps must be in [0, 10000)')
    if any(not 0 < value < 1 for value in (cfg.risk_fraction, cfg.max_position_fraction, cfg.stop_fraction)):
        raise ValueError('risk, position and stop fractions must be in (0, 1)')
    return cfg


def load_candles(path: Path, timeframe_seconds: int) -> tuple[list[Candle], str]:
    raw = path.read_bytes()
    reader = csv.reader(io.StringIO(raw.decode('utf-8')), strict=True)
    candles = []
    try:
        if next(reader, None) != ['timestamp', 'open', 'high', 'low', 'close', 'volume']:
            raise ValueError('CSV line 1: invalid header')
        for row in reader:
            try:
                if len(row) != 6:
                    raise ValueError('expected six fields')
                stamp = datetime.fromisoformat(row[0].replace('Z', '+00:00'))
                if stamp.tzinfo is None or stamp.utcoffset() is None:
                    raise ValueError('timestamp must include timezone')
                candle = Candle(stamp.astimezone(timezone.utc), *(_decimal(v) for v in row[1:]))
                if candles and (candle.open_time - candles[-1].open_time).total_seconds() != timeframe_seconds:
                    raise ValueError('timestamps must be consecutive at configured timeframe')
                candles.append(candle)
            except (ValueError, InvalidOperation, OverflowError) as exc:
                raise ValueError(f'CSV line {reader.line_num}: {exc}') from exc
    except csv.Error as exc:
        raise ValueError(f'CSV line {reader.line_num}: {exc}') from exc
    if not candles:
        raise ValueError('CSV contains no candles')
    return candles, hashlib.sha256(raw).hexdigest()


def serialize_report(report: dict) -> str:
    return json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + '\n'


def write_report(path: Path, report: dict) -> None:
    content = serialize_report(report)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(content)
        os.link(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def run_backtest(candles: list[Candle], config: Config, data_sha256: str) -> dict:
    from .research_engine import simulate

    with localcontext(CONTEXT):
        return simulate(candles, config, data_sha256)
