"""World risk as a percentile of slow news and market series, using only published values."""

from __future__ import annotations

import csv
import hashlib
import io
from bisect import bisect_left, bisect_right
from datetime import date, timedelta
from pathlib import Path

LAGS = {'GPRD': 8, 'USEPUINDXD': 3, 'VIXCLS': 3, 'DTWEXBGS': 11}  # days until a value is surely public
VARIANTS = {'geo': ('GPRD',), 'composite': tuple(LAGS)}
SMOOTH, YEAR = 7, 365
HEADER = ['series', 'date', 'value']


def to_csv(series: dict[str, dict[date, float]]) -> bytes:
    rows = [','.join(HEADER)]
    rows += [f'{name},{day.isoformat()},{series[name][day]!r}' for name in sorted(series) for day in sorted(series[name])]
    return ('\n'.join(rows) + '\n').encode()


def load(path: Path) -> tuple[dict[str, dict[date, float]], str]:
    raw = path.read_bytes()
    rows = csv.reader(io.StringIO(raw.decode('utf-8')))
    if next(rows, None) != HEADER:
        raise ValueError('risk CSV: invalid header')
    series: dict[str, dict[date, float]] = {}
    for name, day, value in rows:
        if name not in LAGS:
            raise ValueError(f'risk CSV: unknown series {name}')
        series.setdefault(name, {})[date.fromisoformat(day)] = float(value)
    return series, hashlib.sha256(raw).hexdigest()


class RiskIndex:
    def __init__(self, series: dict[str, dict[date, float]], variant: str):
        self.names = VARIANTS[variant]
        self.days = {n: sorted(series[n]) for n in self.names}
        self.values = {n: [series[n][d] for d in self.days[n]] for n in self.names}
        self._means: dict[tuple[str, date], float] = {}

    def _mean(self, name: str, last: date) -> float:
        key = name, last
        if key not in self._means:
            days = self.days[name]
            window = self.values[name][bisect_right(days, last - timedelta(days=SMOOTH)):bisect_right(days, last)]
            if not window:
                raise ValueError(f'{name}: no values in the week to {last}')
            self._means[key] = sum(window) / len(window)
        return self._means[key]

    def score(self, decision: date) -> float:
        """Average percentile (0..1) of what was public at 00:00 UTC on `decision`."""
        total = 0.0
        for name in self.names:
            last = decision - timedelta(days=LAGS[name])
            if last > self.days[name][-1] or last - timedelta(days=YEAR + SMOOTH) < self.days[name][0]:
                raise ValueError(f'{name}: history does not cover {decision}')
            past = sorted(self._mean(name, last - timedelta(days=k)) for k in range(1, YEAR + 1))
            total += bisect_left(past, self._mean(name, last)) / YEAR
        return total / len(self.names)


GPR_URL = 'https://www.matteoiacoviello.com/gpr_files/data_gpr_daily_recent.xls'
FIRST_DAY = date(2019, 1, 1)


def _download(name: str, attempts: int = 2) -> dict[date, float]:
    from .feeds import _FRED, fetch_url, parse_fred

    for attempt in range(attempts):
        try:
            if name != 'GPRD':
                rows = parse_fred(fetch_url(f'{_FRED}{name}'))
                return {d: float(r['value']) for r in rows if (d := date.fromisoformat(r['key'])) >= FIRST_DAY}
            import xlrd  # the only dependency: the index is published as an old Excel file

            sheet = xlrd.open_workbook(file_contents=fetch_url(GPR_URL)).sheet_by_index(0)
            day, value = sheet.row_values(0).index('DAY'), sheet.row_values(0).index('GPRD')
            rows = (sheet.row_values(i) for i in range(1, sheet.nrows))
            return {d: float(r[value]) for r in rows
                    if r[value] != '' and (d := date.fromisoformat(str(int(float(r[day]))))) >= FIRST_DAY}
        except OSError:
            if attempt == attempts - 1:
                raise
    raise AssertionError('unreachable')


def fetch(cache: Path | None = None, download=_download) -> dict[str, dict[date, float]]:
    """Download every series; one that fails keeps its cached copy. RiskIndex rejects a stale copy."""
    from concurrent.futures import ThreadPoolExecutor

    series = load(cache)[0] if cache is not None and cache.exists() else {}
    with ThreadPoolExecutor(len(LAGS)) as pool:
        pending = {name: pool.submit(download, name) for name in LAGS}
    for name, result in pending.items():
        try:
            series[name] = result.result()
        except (OSError, ValueError):
            if name not in series:
                raise
    if cache is not None:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(to_csv(series))
    return series
