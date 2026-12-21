"""Append-only hypothesis registry with a sealed holdout.

Design: docs/superpowers/specs/2026-12-21-experiment-registry-holdout-design.md.
Hashes make edits detectable, not impossible: a single local user can always rewrite
files, so git history is the external anchor for the registry.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
from pathlib import Path

from .research import CONTEXT, Config, _decimal, config_to_dict, _unique_object, load_candles, parse_config, serialize_report
from .research_evaluation import drawdown_matched_benchmark, rebalanced_matched_benchmark, run_walk_forward

GENESIS = '0' * 64
DEFAULT_CRITERION = {
    'of_folds': 5,
    'min_folds_beating_capped_benchmark': 4,
    'min_worst_fold_return': '-0.03',
    'mean_return_minus_capped_above': '0',
}
# v2 compares each fold with buy-and-hold sized to the strategy's own max drawdown
# (owner decision 2026-12-21, after H-001 and H-002 failed v1; recorded as a policy record).
DEFAULT_CRITERION_V2 = {
    'version': 2,
    'of_folds': 5,
    'min_folds_beating_matched_benchmark': 4,
    'min_worst_fold_return': '-0.03',
    'mean_return_minus_matched_above': '0',
}
# v3 compares with a constant weight rebalanced on the same daily schedule, sized to the
# strategy's max drawdown, so timing must beat plain rebalancing (decided after H-004/H-005).
DEFAULT_CRITERION_V3 = {
    'version': 3,
    'of_folds': 5,
    'min_folds_beating_rebalanced_benchmark': 4,
    'min_worst_fold_return': '-0.03',
    'mean_return_minus_rebalanced_above': '0',
}
_DEFAULTS = {1: DEFAULT_CRITERION, 2: DEFAULT_CRITERION_V2, 3: DEFAULT_CRITERION_V3}
_KEYS = {1: ('min_folds_beating_capped_benchmark', 'mean_return_minus_capped_above'),
         2: ('min_folds_beating_matched_benchmark', 'mean_return_minus_matched_above'),
         3: ('min_folds_beating_rebalanced_benchmark', 'mean_return_minus_rebalanced_above')}
_KIND = {2: 'matched', 3: 'rebalanced'}
HYPOTHESIS_KEYS = {'id', 'family', 'statement', 'rationale', 'criterion'}
_ID = re.compile(r'H-\d{3,}')
_FAMILY = re.compile(r'[a-z0-9]+(-[a-z0-9]+)*')


class RegistryError(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z')


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _config_dict(cfg: Config) -> dict:
    return config_to_dict(cfg)


def _publish(path: Path, content: bytes) -> None:
    """Write a new file atomically; never replace an existing one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def criterion_version(criterion: dict) -> int:
    return criterion.get('version', 1)


def validate_criterion(criterion: object) -> dict:
    if not isinstance(criterion, dict):
        raise RegistryError('criterion must be an object')
    version = criterion_version(criterion)
    default = _DEFAULTS.get(version) if type(version) is int else None
    if default is None or set(criterion) != set(default):
        raise RegistryError(f'criterion must match a known version; v2 keys: {sorted(DEFAULT_CRITERION_V2)}')
    beat_key, above_key = _KEYS[version]
    folds, beating = criterion['of_folds'], criterion[beat_key]
    if type(folds) is not int or type(beating) is not int or folds < 2 or not 1 <= beating <= folds:
        raise RegistryError('of_folds must be an integer >= 2 and min_folds_beating in [1, of_folds]')
    try:
        worst = _decimal(criterion['min_worst_fold_return'])
        above = _decimal(criterion[above_key])
    except ValueError as exc:
        raise RegistryError(f'criterion: {exc}') from exc
    if (beating * default['of_folds'] < default[beat_key] * folds
            or worst < Decimal(default['min_worst_fold_return'])
            or above < Decimal(default[above_key])):
        raise RegistryError('criterion may tighten the default but not loosen it')
    return criterion


def matched_benchmarks(report: dict, candles, cfg: Config, version: int = 2) -> list[dict]:
    """Per fold, a passive reference sized so its max drawdown does not exceed the strategy's."""
    index = {c.open_time.isoformat(): i for i, c in enumerate(candles)}
    result = []
    for fold in report['folds']:
        start = index[fold['test_start']]
        test = candles[start:start + fold['test_count']]
        target = Decimal(fold['strategy']['max_drawdown'])
        if version == 3:
            result.append(rebalanced_matched_benchmark(test, cfg, target, history=candles[max(0, start - 3):start]))
        else:
            result.append(drawdown_matched_benchmark(test, cfg, target))
    return result


def evaluate(report: dict, criterion: dict, matched: list[dict] | None = None) -> dict:
    """Apply a pre-registered criterion; equal mean returns do not count as an edge."""
    if criterion_version(criterion) in _KIND:
        return _evaluate_matched(report, criterion, matched)
    with localcontext(CONTEXT):
        folds = report['folds']
        capped_mean = sum((Decimal(f['capped_benchmark']['total_return']) for f in folds), Decimal(0)) / len(folds)
        excess = Decimal(report['summary']['mean_return']) - capped_mean
        beating = report['summary']['beating_capped_benchmark_folds']
        worst = Decimal(report['summary']['worst_return'])
        passed = (beating >= criterion['min_folds_beating_capped_benchmark']
                  and worst >= Decimal(criterion['min_worst_fold_return'])
                  and excess > Decimal(criterion['mean_return_minus_capped_above']))
        return dict(passed=passed, folds_beating_capped_benchmark=beating, worst_fold_return=str(worst),
                    mean_return=report['summary']['mean_return'], capped_mean_return=str(capped_mean),
                    mean_return_minus_capped=str(excess))


def _evaluate_matched(report: dict, criterion: dict, matched: list[dict]) -> dict:
    version = criterion_version(criterion)
    kind = _KIND[version]
    beat_key, above_key = _KEYS[version]
    with localcontext(CONTEXT):
        returns = [Decimal(f['strategy']['total_return']) for f in report['folds']]
        references = [Decimal(m['total_return']) for m in matched]
        matched_mean = sum(references, Decimal(0)) / len(references)
        excess = Decimal(report['summary']['mean_return']) - matched_mean
        beating = sum(r > m for r, m in zip(returns, references))
        worst = Decimal(report['summary']['worst_return'])
        passed = (beating >= criterion[beat_key]
                  and worst >= Decimal(criterion['min_worst_fold_return'])
                  and excess > Decimal(criterion[above_key]))
        return {'passed': passed, 'criterion_version': version, f'folds_beating_{kind}_benchmark': beating,
                'worst_fold_return': str(worst), 'mean_return': report['summary']['mean_return'],
                f'{kind}_mean_return': str(matched_mean), f'mean_return_minus_{kind}': str(excess),
                'matched_benchmarks': matched}


def _summary(e: dict) -> str:
    kind = _KIND.get(e.get('criterion_version'), 'capped')
    return (f"mean {e['mean_return']} vs {kind} {e[f'{kind}_mean_return']}, "
            f"beating {kind} {e[f'folds_beating_{kind}_benchmark']} folds, worst {e['worst_fold_return']}")


class Registry:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.path = self.root / 'registry.jsonl'
        self.manifest_path = self.root / 'manifest.json'
        self.runs = self.root / 'runs'

    # storage -----------------------------------------------------------------

    def records(self) -> list[dict]:
        """Read and verify every record; any inconsistency fails closed."""
        if not self.path.exists():
            return []
        raw = self.path.read_bytes()
        if raw and not raw.endswith(b'\n'):
            raise RegistryError('registry ends with a partial record')
        previous, result = GENESIS, []
        for number, line in enumerate(raw.splitlines(), 1):
            try:
                record = json.loads(line)
            except ValueError as exc:
                raise RegistryError(f'record {number} is not valid JSON') from exc
            body = {k: v for k, v in record.items() if k != 'sha256'}
            if (_canonical(record) != line or record.get('seq') != number
                    or record.get('prev_sha256') != previous or record.get('sha256') != _sha(_canonical(body))):
                raise RegistryError(f'record {number}: hash chain broken')
            previous = record['sha256']
            result.append(record)
        return result

    def _append(self, records: list[dict], record_type: str, **payload) -> dict:
        body = dict(payload, type=record_type, seq=len(records) + 1,
                    prev_sha256=records[-1]['sha256'] if records else GENESIS, recorded_at=_now())
        record = dict(body, sha256=_sha(_canonical(body)))
        existing = self.path.read_bytes() if self.path.exists() else b''
        self.root.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.root, delete=False) as stream:
            stream.write(existing + _canonical(record) + b'\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(stream.name, self.path)
        return record

    def _state(self) -> tuple[list[dict], dict]:
        records = self.records()
        epochs = [r for r in records if r['type'] == 'epoch']
        if not epochs or not self.manifest_path.exists():
            raise RegistryError('registry is not initialized; run `research init`')
        if _sha(self.manifest_path.read_bytes()) != epochs[-1]['manifest_sha256']:
            raise RegistryError('manifest changed without a new epoch')
        return records, json.loads(self.manifest_path.read_text())

    @staticmethod
    def _find(records: list[dict], record_type: str, hypothesis_id: str) -> list[dict]:
        return [r for r in records if r['type'] == record_type and r.get('hypothesis_id') == hypothesis_id]

    @staticmethod
    def _policy(records: list[dict]) -> int:
        versions = [r['criterion_version'] for r in records if r['type'] == 'policy']
        return versions[-1] if versions else 1

    def _evaluate(self, report: dict, criterion: dict, candles, cfg: Config) -> dict:
        version = criterion_version(criterion)
        matched = matched_benchmarks(report, candles, cfg, version) if version in _KIND else None
        return evaluate(report, criterion, matched)

    def set_policy(self, version: int, reason: str) -> dict:
        records, _ = self._state()
        current = self._policy(records)
        if type(version) is not int or version <= current or version not in _DEFAULTS:
            raise RegistryError(f'criterion policy can only move forward from version {current}')
        if not isinstance(reason, str) or not reason.strip():
            raise RegistryError('a policy change needs a reason')
        return self._append(records, 'policy', criterion_version=version, previous_version=current,
                            reason=reason.strip(), default_criterion=_DEFAULTS[version])

    def _hypothesis(self, records: list[dict], hypothesis_id: str) -> dict:
        found = [r for r in records if r['type'] == 'hypothesis' and r['hypothesis_id'] == hypothesis_id]
        if not found:
            raise RegistryError(f'unknown hypothesis {hypothesis_id}')
        return found[0]

    def _load(self, path: Path, manifest: dict, part: str):
        candles, digest = load_candles(path, manifest['timeframe_seconds'])
        sealed = manifest[part]
        if digest != sealed['sha256']:
            raise RegistryError(f'data does not match the sealed {part} dataset')
        step = timedelta(seconds=manifest['timeframe_seconds'])
        if _iso(candles[0].open_time) < sealed['start'] or _iso(candles[-1].open_time + step) > sealed['end']:
            raise RegistryError(f'data falls outside the {part} period')
        return candles, digest

    def _config(self, path: Path, manifest: dict) -> Config:
        cfg = parse_config(path.read_text(encoding='utf-8'))
        if cfg.symbol != manifest['symbol'] or cfg.timeframe_seconds != manifest['timeframe_seconds']:
            raise RegistryError('config symbol and timeframe must match the manifest')
        return cfg

    def _report(self, candles, cfg: Config, digest: str, folds: int) -> tuple[dict, bytes]:
        report = run_walk_forward(candles, cfg, digest, folds=folds)
        return report, serialize_report(report).encode()

    def _save_report(self, content: bytes) -> str:
        digest = _sha(content)
        target = self.runs / f'{digest}.json'
        if not target.exists():
            _publish(target, content)
        return digest

    # commands ----------------------------------------------------------------

    def init(self, development: Path, holdout: Path, *, holdout_start: datetime, holdout_end: datetime,
             symbol: str, timeframe_seconds: int, max_reads_total: int = 5) -> dict:
        if self.manifest_path.exists() or self.path.exists():
            raise RegistryError('registry already initialized')
        if type(max_reads_total) is not int or max_reads_total < 1:
            raise RegistryError('max_reads_total must be a positive integer')
        step = timedelta(seconds=timeframe_seconds)
        dev, dev_hash = load_candles(development, timeframe_seconds)
        hold, hold_hash = load_candles(holdout, timeframe_seconds)
        if dev[-1].open_time + step > holdout_start:
            raise RegistryError('development data must end before holdout_start')
        if hold[0].open_time < holdout_start or hold[-1].open_time + step > holdout_end:
            raise RegistryError('holdout data must lie within [holdout_start, holdout_end)')
        manifest = dict(schema_version=1, epoch=1, symbol=symbol, timeframe_seconds=timeframe_seconds,
                        development=dict(sha256=dev_hash, start=_iso(dev[0].open_time),
                                         end=_iso(holdout_start), count=len(dev)),
                        holdout=dict(sha256=hold_hash, start=_iso(holdout_start), end=_iso(holdout_end),
                                     count=len(hold), max_reads_total=max_reads_total))
        content = (json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode()
        _publish(self.manifest_path, content)
        return self._append([], 'epoch', epoch=1, manifest_sha256=_sha(content))

    def add_hypothesis(self, path: Path) -> dict:
        records, _ = self._state()
        try:
            values = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=_unique_object)
        except ValueError as exc:
            raise RegistryError(f'hypothesis file: {exc}') from exc
        if not isinstance(values, dict) or set(values) != HYPOTHESIS_KEYS:
            raise RegistryError(f'hypothesis must contain exactly {sorted(HYPOTHESIS_KEYS)}')
        if not isinstance(values['id'], str) or not _ID.fullmatch(values['id']):
            raise RegistryError('id must look like H-001')
        if not isinstance(values['family'], str) or not _FAMILY.fullmatch(values['family']):
            raise RegistryError('family must be lowercase words joined by hyphens')
        for key in ('statement', 'rationale'):
            if not isinstance(values[key], str) or not values[key].strip():
                raise RegistryError(f'{key} must be a nonempty string')
        validate_criterion(values['criterion'])
        policy = self._policy(records)
        if criterion_version(values['criterion']) != policy:
            raise RegistryError(f'new hypotheses must use criterion version {policy}')
        if any(r['type'] == 'hypothesis' and r['hypothesis_id'] == values['id'] for r in records):
            raise RegistryError(f"hypothesis {values['id']} already exists")
        return self._append(records, 'hypothesis', hypothesis_id=values['id'], family=values['family'],
                            statement=values['statement'], rationale=values['rationale'],
                            criterion=values['criterion'])

    def run(self, hypothesis_id: str, config_path: Path, data_path: Path) -> dict:
        records, manifest = self._state()
        hypothesis = self._hypothesis(records, hypothesis_id)
        if self._find(records, 'freeze', hypothesis_id):
            raise RegistryError(f'{hypothesis_id} is frozen; register a new hypothesis to keep exploring')
        cfg = self._config(config_path, manifest)
        candles, digest = self._load(data_path, manifest, 'development')
        criterion = hypothesis['criterion']
        report, content = self._report(candles, cfg, digest, criterion['of_folds'])
        result = self._evaluate(report, criterion, candles, cfg)
        family_runs = [r for r in records if r['type'] == 'run' and r['family'] == hypothesis['family']]
        config = _config_dict(cfg)
        record = self._append(
            records, 'run', hypothesis_id=hypothesis_id, family=hypothesis['family'],
            attempt_in_family=len(family_runs) + 1,
            attempt_total=sum(r['type'] == 'run' for r in records) + 1,
            config=config, config_sha256=_sha(_canonical(config)), data_sha256=digest,
            report_sha256=_sha(content), evaluation=result, development_criterion_met=result['passed'])
        self._save_report(content)
        return record

    def freeze(self, hypothesis_id: str, config_path: Path) -> dict:
        records, manifest = self._state()
        self._hypothesis(records, hypothesis_id)
        if self._find(records, 'freeze', hypothesis_id):
            raise RegistryError(f'{hypothesis_id} is already frozen')
        config = _config_dict(self._config(config_path, manifest))
        config_hash = _sha(_canonical(config))
        if not any(r['config_sha256'] == config_hash for r in self._find(records, 'run', hypothesis_id)):
            raise RegistryError('no development run of this hypothesis used this config')
        return self._append(records, 'freeze', hypothesis_id=hypothesis_id, config=config,
                            config_sha256=config_hash)

    def holdout(self, hypothesis_id: str, data_path: Path) -> dict:
        records, manifest = self._state()
        hypothesis = self._hypothesis(records, hypothesis_id)
        frozen = self._find(records, 'freeze', hypothesis_id)
        if not frozen:
            raise RegistryError(f'{hypothesis_id} is not frozen')
        if self._find(records, 'holdout', hypothesis_id):
            raise RegistryError(f'{hypothesis_id} has already read the holdout')
        epoch = manifest['epoch']
        used = sum(r['type'] == 'holdout' and r['epoch'] == epoch for r in records)
        if used >= manifest['holdout']['max_reads_total']:
            raise RegistryError('holdout read budget for this epoch is exhausted')
        candles, digest = self._load(data_path, manifest, 'holdout')
        cfg = parse_config(json.dumps(frozen[0]['config']))
        report, content = self._report(candles, cfg, digest, hypothesis['criterion']['of_folds'])
        result = self._evaluate(report, hypothesis['criterion'], candles, cfg)
        family_runs = sum(r['type'] == 'run' and r['family'] == hypothesis['family'] for r in records)
        # Record before saving the report, so a crash can never leave an uncounted read.
        record = self._append(
            records, 'holdout', hypothesis_id=hypothesis_id, epoch=epoch, config=frozen[0]['config'],
            data_sha256=digest, report_sha256=_sha(content), evaluation=result,
            verdict='pass' if result['passed'] else 'fail',
            development_runs_in_family=family_runs, holdout_reads_used=used + 1)
        self._save_report(content)
        return record

    def verify(self) -> str:
        records, manifest = self._state()
        return f"ok: {len(records)} records, epoch {manifest['epoch']}"

    def status(self) -> str:
        records, manifest = self._state()
        hold = manifest['holdout']
        used = sum(r['type'] == 'holdout' and r['epoch'] == manifest['epoch'] for r in records)
        lines = [f"epoch {manifest['epoch']}: {manifest['symbol']} {manifest['timeframe_seconds']}s, "
                 f"development until {manifest['development']['end']}, holdout {hold['start']}..{hold['end']}, "
                 f"holdout reads {used}/{hold['max_reads_total']}, criterion policy {self._policy(records)}"]
        families: dict[str, int] = {}
        for record in records:
            if record['type'] == 'run':
                families[record['family']] = families.get(record['family'], 0) + 1
        for record in (r for r in records if r['type'] == 'hypothesis'):
            hid = record['hypothesis_id']
            runs = self._find(records, 'run', hid)
            holdout = self._find(records, 'holdout', hid)
            state = (f"holdout {holdout[0]['verdict']}" if holdout
                     else 'frozen' if self._find(records, 'freeze', hid) else 'exploring')
            met = sum(r['development_criterion_met'] for r in runs)
            lines.append(f"{hid} [{record['family']}] {state}; runs {len(runs)}, criterion met on development "
                         f"{met}/{len(runs)}: {record['statement']}")
        lines.append('runs per family: ' + (', '.join(f'{k} {v}' for k, v in sorted(families.items())) or 'none'))
        return '\n'.join(lines)


# CLI ---------------------------------------------------------------------------


def add_parser(commands, datetime_arg) -> None:
    research = commands.add_parser('research', help='pre-registered hypotheses and sealed holdout')
    research.add_argument('--root', type=Path, default=Path('research'), help='registry directory')
    sub = research.add_subparsers(dest='research_command', required=True)
    init = sub.add_parser('init', help='seal development and holdout datasets')
    init.add_argument('--development', type=Path, required=True)
    init.add_argument('--holdout', type=Path, required=True)
    init.add_argument('--holdout-start', type=datetime_arg, required=True)
    init.add_argument('--holdout-end', type=datetime_arg, required=True)
    init.add_argument('--symbol', required=True)
    init.add_argument('--timeframe-seconds', type=int, required=True)
    init.add_argument('--max-holdout-reads', type=int, default=5)
    fetch = sub.add_parser('fetch', help='download public Binance candles as strict CSV, printing only count and hash')
    fetch.add_argument('--market', choices=('spot', 'futures', 'funding'), default='spot')
    fetch.add_argument('--symbol', default='BTCUSDT')
    fetch.add_argument('--interval', default='4h')
    fetch.add_argument('--start-time', type=datetime_arg, required=True)
    fetch.add_argument('--end-time', type=datetime_arg, required=True)
    fetch.add_argument('--output', type=Path, required=True)
    hyp = sub.add_parser('hypothesis', help='register a hypothesis and its decision criterion')
    hyp.add_argument('--file', type=Path, required=True)
    run = sub.add_parser('run', help='walk-forward on development data, recorded')
    run.add_argument('--id', required=True)
    run.add_argument('--config', type=Path, required=True)
    run.add_argument('--data', type=Path, required=True)
    freeze = sub.add_parser('freeze', help='fix the final config before the holdout')
    freeze.add_argument('--id', required=True)
    freeze.add_argument('--config', type=Path, required=True)
    holdout = sub.add_parser('holdout', help='single holdout evaluation of a frozen hypothesis')
    holdout.add_argument('--id', required=True)
    holdout.add_argument('--data', type=Path, required=True)
    policy = sub.add_parser('policy', help='move the default criterion to a newer version (one way)')
    policy.add_argument('--criterion-version', type=int, required=True)
    policy.add_argument('--reason', required=True)
    sub.add_parser('status', help='hypotheses, attempts and holdout budget')
    sub.add_parser('verify', help='check hash chain and manifest')


def _fetch(args) -> str:
    from .data import load_binance_klines_range

    if args.market == 'funding':
        from .futures_data import funding_csv_bytes, load_funding_range

        events = load_funding_range(args.symbol, args.start_time, args.end_time)
        content = funding_csv_bytes(events)
        _publish(args.output, content)
        return f'{len(events)} funding payments, sha256 {_sha(content)}'
    candles = load_binance_klines_range(args.symbol, args.interval, args.start_time, args.end_time, market=args.market)
    rows = ['timestamp,open,high,low,close,volume']
    rows += [','.join([_iso(c.open_time), *(format(v, 'f') for v in (c.open, c.high, c.low, c.close, c.volume))])
             for c in candles]
    content = ('\n'.join(rows) + '\n').encode()
    _publish(args.output, content)
    return f'{len(candles)} candles, sha256 {_sha(content)}'


def main(args) -> int:
    reg = Registry(args.root)
    command = args.research_command
    if command == 'init':
        reg.init(args.development, args.holdout, holdout_start=args.holdout_start, holdout_end=args.holdout_end,
                 symbol=args.symbol, timeframe_seconds=args.timeframe_seconds, max_reads_total=args.max_holdout_reads)
        message = reg.status()
    elif command == 'fetch':
        message = _fetch(args)
    elif command == 'hypothesis':
        message = f"registered {reg.add_hypothesis(args.file)['hypothesis_id']}"
    elif command == 'run':
        record = reg.run(args.id, args.config, args.data)
        message = (f"{args.id} attempt {record['attempt_in_family']} in {record['family']}: "
                   f"{_summary(record['evaluation'])}; criterion met: {record['development_criterion_met']}")
    elif command == 'freeze':
        message = f"froze {args.id} config {reg.freeze(args.id, args.config)['config_sha256'][:12]}"
    elif command == 'holdout':
        record = reg.holdout(args.id, args.data)
        message = (f"{args.id} holdout verdict: {record['verdict'].upper()} ({_summary(record['evaluation'])}; "
                   f"after {record['development_runs_in_family']} development runs in family)")
    elif command == 'policy':
        record = reg.set_policy(args.criterion_version, args.reason)
        message = f"criterion policy {record['previous_version']} -> {record['criterion_version']}"
    elif command == 'verify':
        message = reg.verify()
    else:
        message = reg.status()
    sys.stdout.write(message + '\n')
    return 0
