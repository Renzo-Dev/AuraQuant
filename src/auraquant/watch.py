"""Warn on the Windows desktop when a collector or a shadow journal stops updating."""

from __future__ import annotations

import base64
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .dashboard import render
from .feeds import SOURCES
from .live import view

FEED_LIMIT = timedelta(hours=6)    # collected hourly
SHADOW_LIMIT = timedelta(hours=9)  # recorded every 4 hours
REPEAT = timedelta(hours=24)
DATA = Path.home() / '.local/share/auraquant'
_POWERSHELL = '/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe'


def _age(now: datetime, text: str) -> timedelta:
    return now - datetime.fromisoformat(text.replace('Z', '+00:00'))


def problems(health: Path, roots: list[Path], sources: list[str], now: datetime) -> list[str]:
    found = []
    seen = json.loads(health.read_text()) if health.exists() else {}
    for name in sources:
        if name not in seen:
            found.append(f'источник {name}: ни разу не отработал')
        elif _age(now, seen[name]) > FEED_LIMIT:
            found.append(f'источник {name}: молчит с {seen[name]}')
    for root in roots:
        if not (root / 'plan.json').exists():
            found.append(f'{root.name}: нет плана')
            continue
        log = root / 'log.jsonl'
        last = {}
        for line in log.read_text().splitlines() if log.exists() else []:
            record = json.loads(line)
            last[record['name']] = record['recorded_at']
        for name in json.loads((root / 'plan.json').read_text())['configs']:
            if name not in last or _age(now, last[name]) > SHADOW_LIMIT:
                found.append(f'shadow {name}: нет записей с {last.get(name, "самого начала")}')
    return found


def check(health: Path, roots: list[Path], sources: list[str], state: Path, notify, now: datetime) -> list[str]:
    """Notify about current problems, at most once per REPEAT unless a new one appears."""
    found = problems(health, roots, sources, now)
    subjects = sorted(line.split(':')[0] for line in found)
    previous = json.loads(state.read_text()) if state.exists() else {}
    repeat = previous and _age(now, previous['at']) < REPEAT and set(subjects) <= set(previous['subjects'])
    if found and not repeat:
        notify('\n'.join(found))
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text(json.dumps(dict(at=now.isoformat(), subjects=subjects)))
    elif not found:
        state.unlink(missing_ok=True)
    return found


def popup(text: str) -> None:
    quoted = text.replace("'", "''")
    script = f"(New-Object -ComObject WScript.Shell).Popup('{quoted}', 3600, 'AuraQuant', 48)"
    encoded = base64.b64encode(script.encode('utf-16-le')).decode()
    subprocess.Popen([_POWERSHELL, '-NoProfile', '-EncodedCommand', encoded], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def add_parser(commands) -> None:
    commands.add_parser('watch', help='warn when collectors or shadow journals stop updating')


def main(args) -> int:
    now = datetime.now(timezone.utc)
    shadows = [Path('research/shadow'), Path('research/shadow-trend')]
    found = check(DATA / 'feeds/health.json', shadows, [s['name'] for s in SOURCES], DATA / 'alert.json', popup, now)
    page = render(DATA / 'feeds/journal.jsonl', shadows, [Path('research'), Path('research/eth')], found, now,
                  DATA / 'signals.json', DATA / 'premium.json', DATA / 'signals-history.jsonl', view(DATA),
                  demo=DATA / 'demo.json')
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / 'dashboard.html').write_text(page, encoding='utf-8')
    sys.stdout.write('\n'.join(found or ['ok']) + '\n')
    return 0
