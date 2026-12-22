"""Shadow mode: record what frozen perpetual configs decide on new data. No orders, no keys.

Each tick downloads public data since the plan start, replays the simulator and appends one
hash-chained record per config. A decision recorded more than one bar after its time is flagged
`late`: it could have been computed with hindsight and is weaker evidence.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from decimal import localcontext
from pathlib import Path

from .carry import FUNDING_SECONDS, build_bars
from .registry import GENESIS, RegistryError, _canonical, _iso, _publish, _sha
from .research import CONTEXT, config_to_dict, parse_config
from .research_engine import simulate

WARMUP = timedelta(days=45)  # longest signal window is 30 days


def _time(text: str) -> datetime:
    return datetime.fromisoformat(text.replace('Z', '+00:00'))


def _floor_time(value: datetime, seconds: int) -> datetime:
    return datetime.fromtimestamp(int(value.timestamp()) // seconds * seconds, timezone.utc)


def init(root: Path, config_paths: list[Path], *, start: datetime) -> None:
    """Fix the start and the configs. Both are copied into the plan and cannot change later."""
    if (root / 'plan.json').exists():
        raise RegistryError('shadow plan already exists')
    if start != _floor_time(start, 86400):
        raise RegistryError('start must be a UTC midnight')
    configs = {}
    for path in config_paths:
        cfg = parse_config(path.read_text(encoding='utf-8'))
        if getattr(cfg, 'strategy', None) not in ('carry', 'tsmom'):
            raise RegistryError('shadow mode supports carry and tsmom configs only')
        configs[f'{cfg.symbol}/{path.stem}'] = config_to_dict(cfg)
    if not configs:
        raise RegistryError('at least one config is required')
    plan = dict(start=_iso(start), configs=configs)
    _publish(root / 'plan.json', (json.dumps(plan, indent=2, sort_keys=True) + '\n').encode())


def _read(root: Path) -> tuple[dict, str, list[dict]]:
    path = root / 'plan.json'
    if not path.exists():
        raise RegistryError('no shadow plan; run `forward init`')
    content = path.read_bytes()
    log = root / 'log.jsonl'
    records, previous = [], _sha(content)  # the chain starts at the plan, so editing it is detected
    for number, line in enumerate(log.read_bytes().splitlines() if log.exists() else [], 1):
        record = json.loads(line)
        body = {k: v for k, v in record.items() if k != 'sha256'}
        if record.get('prev_sha256') != previous or record.get('sha256') != _sha(_canonical(body)):
            raise RegistryError(f'record {number}: hash chain broken')
        previous = record['sha256']
        records.append(record)
    return json.loads(content), previous, records


def load_market(symbol: str, start: datetime, end: datetime, timeframe_seconds: int = 14400):
    from .data import load_binance_klines_range
    from .futures_data import load_funding_range

    spot, perp, mark = (load_binance_klines_range(symbol, '4h', start, end, market=m)
                        for m in ('spot', 'futures', 'mark'))
    funding_end = _floor_time(end + timedelta(seconds=FUNDING_SECONDS - 1), FUNDING_SECONDS)
    funding = load_funding_range(symbol, start, funding_end)
    if not spot or spot[-1].open_time + timedelta(seconds=timeframe_seconds) != end:
        raise ValueError('the latest completed candle is not available yet')
    return build_bars(spot, perp, funding, timeframe_seconds, mark=mark)


def tick(root: Path, *, now: datetime | None = None, load=load_market) -> list[dict]:
    """Append a record for every config that has a newly completed bar; return the new records."""
    now = now or datetime.now(timezone.utc)
    plan, previous, records = _read(root)
    start = _time(plan['start'])
    appended, cache, errors = [], {}, []
    for name, values in plan['configs'].items():
        cfg = parse_config(json.dumps(values))
        step = timedelta(seconds=cfg.timeframe_seconds)
        as_of = _floor_time(now, cfg.timeframe_seconds)
        done = [r for r in records if r['name'] == name]
        last = _time(done[-1]['as_of']) if done else start
        if as_of <= last:
            continue
        try:
            if cfg.symbol not in cache:
                cache[cfg.symbol] = load(cfg.symbol, start - WARMUP, as_of)
            bars = cache[cfg.symbol]
            split = sum(b.open_time < start for b in bars)
            decisions = []
            with localcontext(CONTEXT):
                report = simulate(bars[split:], cfg, _sha(repr(bars).encode()), history=bars[:split],
                                  decisions=decisions)
        except (OSError, ValueError) as exc:
            errors.append(f'{name}: {exc}')
            continue
        body = dict(
            name=name, as_of=_iso(as_of), recorded_at=_iso(now.replace(microsecond=0)), prev_sha256=previous,
            decisions=[dict(time=_iso(t), action=a, late=now - t > step) for t, a in decisions if t > last],
            data_sha256=report['data_sha256'],
            **{k: report[k] for k in ('final_equity', 'total_return', 'max_drawdown', 'quantity',
                                      'short_quantity', 'funding_income', 'fees', 'liquidations', 'trade_count')
               if k in report})
        record = dict(body, sha256=_sha(_canonical(body)))
        root.mkdir(parents=True, exist_ok=True)
        with (root / 'log.jsonl').open('ab') as stream:
            stream.write(_canonical(record) + b'\n')
        previous = record['sha256']
        appended.append(record)
    if errors:
        raise RegistryError(f'{len(appended)} recorded, failed: ' + '; '.join(errors))
    return appended


def status(root: Path) -> str:
    plan, _, records = _read(root)
    lines = [f"shadow since {plan['start']}, records {len(records)}; observation only, no config passed a holdout"]
    for name in plan['configs']:
        mine = [r for r in records if r['name'] == name]
        if not mine:
            lines.append(f'{name}: nothing recorded yet')
            continue
        decisions = [d for r in mine for d in r['decisions']]
        last = mine[-1]
        lines.append(f"{name}: return {float(last['total_return']):+.4%}, position {last['quantity']}, "
                     f"last decision {decisions[-1]['action'] if decisions else 'none'}, "
                     f"late {sum(d['late'] for d in decisions)}/{len(decisions)}, as of {last['as_of']}")
    return '\n'.join(lines)


def add_parser(commands) -> None:
    parser = commands.add_parser('forward', help='shadow mode: record decisions on new data, no orders')
    parser.add_argument('--root', type=Path, default=Path('research/shadow'))
    sub = parser.add_subparsers(dest='forward_command', required=True)
    create = sub.add_parser('init', help='freeze configs; starts at the current UTC day')
    create.add_argument('--config', type=Path, action='append', required=True)
    sub.add_parser('tick', help='record newly completed bars')
    sub.add_parser('status', help='summary of the recorded decisions')


def main(args) -> int:
    if args.forward_command == 'init':
        init(args.root, args.config, start=_floor_time(datetime.now(timezone.utc), 86400))
    elif args.forward_command == 'tick':
        sys.stdout.write(f'recorded {len(tick(args.root))}\n')
    sys.stdout.write(status(args.root) + '\n')
    return 0
