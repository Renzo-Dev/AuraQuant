"""Current directions of the trend and news-confirmed rules. Information only: no orders, no proven edge.

Computed from spot candles, whose public mirror stays reachable when the futures API does not. The
tested rules used perpetual prices, so a near-zero 28-day move may rarely differ in sign.
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
from functools import partial
from pathlib import Path

from .data import load_binance_klines_range
from .georisk import _closes_day, _trend, agreed, warmup
from .research import CONTEXT, parse_config
from .riskindex import RiskIndex
from .vol_target import SECONDS_PER_YEAR, realized_volatility, target_weight

NAMES = {1: 'ЛОНГ', -1: 'ШОРТ', 0: 'ВНЕ РЫНКА'}
CONFIGS = {'BTCUSDT': Path('research/configs'), 'ETHUSDT': Path('research/eth/configs')}


def daily(candles, series: dict, configs: Path, start: datetime) -> list[dict]:
    """One row per UTC day close after `start`: price, trend, risk scores and each rule's direction."""
    cfg = parse_config((configs / 'georisk-geo.json').read_text(encoding='utf-8'))
    indices = {v: RiskIndex(series, v) for v in ('geo', 'composite')}
    rows = []
    with localcontext(CONTEXT):
        for i, bar in enumerate(candles):
            closed = bar.open_time + timedelta(seconds=cfg.timeframe_seconds)
            if closed <= start or not _closes_day(bar, cfg.timeframe_seconds):
                continue
            if i + 1 < warmup(cfg):
                raise ValueError('not enough history before the first day')
            closes = [c.close for c in candles[i + 1 - warmup(cfg):i + 1]]
            volatility = realized_volatility(closes, cfg.vol_window, Decimal(SECONDS_PER_YEAR) / cfg.timeframe_seconds)
            row = dict(day=closed.date().isoformat(), price=str(bar.close), trend=_trend(closes, cfg.lookback),
                       size=float(round(target_weight(volatility, cfg.target_volatility, cfg.max_position_fraction), 3)))
            for name, index in indices.items():
                row[f'{name}_risk'] = round(index.score(closed.date()), 3)
                row[name] = agreed(row['trend'], index.score(closed.date()))
            rows.append(row)
    return rows


# Some Binance addresses are unreachable here, and each one is waited for in turn.
quick_load = partial(load_binance_klines_range, timeout=3)


def collect(series: dict, days: int, now: datetime | None = None, load=quick_load) -> dict[str, list]:
    now = now or datetime.now(timezone.utc)
    end = datetime.fromtimestamp(int(now.timestamp()) // 86400 * 86400, timezone.utc)
    start = end - timedelta(days=days)
    with ThreadPoolExecutor(len(CONFIGS)) as pool:
        loaded = list(pool.map(lambda s: load(s, '4h', start - timedelta(days=35), end), CONFIGS))
    return {s: daily(c, series, CONFIGS[s], start) for s, c in zip(CONFIGS, loaded)}


def update(folder: Path, notify, now: datetime, fetch=None, load=quick_load, days: int = 23) -> bool:
    """Compute once per UTC day; announce a changed direction. Returns whether anything was computed."""
    from .riskindex import fetch as fetch_risk

    path = folder / 'signals.json'
    previous = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    if previous.get('day') == now.date().isoformat():
        return False
    rows = collect(fetch() if fetch else fetch_risk(folder / 'risk.csv'), days, now, load)
    changed = []
    for symbol, history in rows.items():
        last = history[-1]
        before = previous.get('symbols', {}).get(symbol)
        if before is None or before[-1]['composite'] != last['composite']:
            changed.append(f"{symbol}: {NAMES[last['composite']]}, цена {float(last['price']):.0f}, "
                           f"размер {last['size'] if last['composite'] else 0:.0%}")
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / 'signals-history.jsonl').open('a', encoding='utf-8') as stream:
        for symbol, history in rows.items():
            stream.write(json.dumps(dict(history[-1], symbol=symbol, computed_at=now.isoformat())) + '\n')
    path.write_text(json.dumps(dict(day=now.date().isoformat(), symbols=rows)), encoding='utf-8')
    if changed:
        notify('Сигнал (преимущество НЕ доказано)\n' + '\n'.join(changed))
    return True


def add_parser(commands) -> None:
    commands.add_parser('signals', help='daily BTC and ETH directions; information only, unproven')


def main(args) -> int:
    from . import demo, live, premium, risk
    from .watch import DATA, popup

    try:
        sys.stdout.write(f'premium: {premium.update(DATA, popup, datetime.now(timezone.utc))}\n')
    except (OSError, ValueError) as error:  # must not stop the daily signals
        sys.stdout.write(f'premium: {error}\n')
    try:
        sys.stdout.write(f'tickets: {live.update(DATA, datetime.now(timezone.utc))}\n')
    except (OSError, ValueError, KeyError) as error:
        sys.stdout.write(f'tickets: {error!r}\n')
    try:
        client = demo.connect()
        if client:
            said = demo.run(DATA, client, datetime.now(timezone.utc), risk.load_limits(demo.LIMITS))
            sys.stdout.write(f'demo: {said}\n')
    except (OSError, ValueError, KeyError, demo.Refused) as error:
        sys.stdout.write(f'demo: {error!r}\n')
    for attempt in range(3):
        try:
            computed = update(DATA, popup, datetime.now(timezone.utc))
            break
        except OSError:
            if attempt == 2:
                raise
    sys.stdout.write('computed\n' if computed else 'already computed today\n')
    return 0
