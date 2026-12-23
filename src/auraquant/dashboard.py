"""One local, static HTML page over the journals. Feed text is untrusted and always escaped."""

from __future__ import annotations

import json
from datetime import date, datetime
from html import escape
from pathlib import Path

from .dated import EDGE

_STYLE = """:root{color-scheme:light dark}body{font:15px/1.5 system-ui,sans-serif;max-width:900px;margin:24px auto;padding:0 16px}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:4px 8px;border-bottom:1px solid #8884}
h2{margin-top:32px}.bad{color:#c0392b}.ok{color:#1e8449}small{opacity:.7}"""


def _rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()] if path.exists() else []


def _table(head: list[str], rows: list[list[str]]) -> str:
    """Cells must already be safe HTML."""
    if not rows:
        return '<p>Пока пусто.</p>'
    cells = lambda tag, row: ''.join(f'<{tag}>{c}</{tag}>' for c in row)
    return f"<table><tr>{cells('th', head)}</tr>{''.join(f'<tr>{cells(chr(116) + chr(100), r)}</tr>' for r in rows)}</table>"


def _shadow(roots: list[Path]) -> list[list[str]]:
    result = []
    for root in roots:
        if not (root / 'plan.json').exists():
            continue
        records = _rows(root / 'log.jsonl')
        for name in json.loads((root / 'plan.json').read_text())['configs']:
            mine = [r for r in records if r['name'] == name]
            if not mine:
                result.append([escape(name), '—', '—', '—', '—'])
                continue
            decisions = [d for r in mine for d in r['decisions']]
            last = mine[-1]
            result.append([escape(name), f"{float(last['total_return']):+.2%}", escape(last['quantity']),
                           escape(decisions[-1]['action']) if decisions else '—', escape(last['as_of'])])
    return result


def _signals(path: Path) -> str:
    if not path.exists():
        return '<p>Пока пусто.</p>'
    from .signals import NAMES

    data = json.loads(path.read_text(encoding='utf-8'))
    today = [[escape(s), f"<b>{NAMES[r['composite']]}</b>", NAMES[r['trend']], f"{r['geo_risk']:.0%}",
              f"{r['composite_risk']:.0%}", f"{float(r['price']):.0f}", escape(r['day'])]
             for s, rows in data['symbols'].items() for r in rows[-1:]]
    return ('<p class="bad">Преимущество не доказано: правило не прошло ни историю, ни 2026 год.</p>'
            + _table(['Монета', 'Сигнал', 'Только тренд', 'Геориск', 'Общий фон', 'Цена', 'День'], today)
            + '<small>Геориск и фон: 50% — обычный уровень за год. Лонг при росте и фоне ниже 50%, '
              'шорт при падении и фоне выше 50%.</small>')


def _premium(path: Path, now: datetime) -> str:
    if not path.exists():
        return '<p>Пока пусто.</p>'
    data = json.loads(path.read_text(encoding='utf-8'))
    old = (now.date() - date.fromisoformat(data['day'])).days
    rows = [[escape(r['symbol']), escape(r['expiry']), f"{r['spot']:.0f}", f"{r['future']:.0f}", f"{r['premium']:+.2%}",
             f"{r['gain']:+.2%}", f"{r['yearly']:+.1%}", '<b class="ok">большая</b>' if r['large'] else 'маленькая']
            for r in data['rows']]
    return ((f'<p class="bad">Данные устарели: последний расчёт {escape(data["day"])}.</p>' if old > 2 else '')
            + _table(['Монета', 'Фьючерс до', 'Цена монеты', 'Цена фьючерса', 'Разница', 'Итог к сроку', 'В год', 'Оценка'], rows)
            + f'<small>Расчёт на {escape(data["day"])}, по ценам закрытия предыдущего дня. Купить монету, продать фьючерс, '
              f'держать до срока. Итог и «в год» — на все вложенные деньги, после комиссий. Большая: выше '
              f'{data["cash"] + EDGE:.1%} в год (безрисковая ставка {data["cash"]:.1%} плюс {EDGE:.0%}). Способ не прошёл '
              f'проверку: при резком росте цены не хватает залога, и итог выходит меньше.</small>')


def _hypotheses(roots: list[Path]) -> list[list[str]]:
    result = []
    for root in roots:
        records = _rows(root / 'registry.jsonl')
        for h in (r for r in records if r['type'] == 'hypothesis'):
            mine = [r for r in records if r.get('hypothesis_id') == h['hypothesis_id']]
            holdout = [r for r in mine if r['type'] == 'holdout']
            if holdout:
                state = 'прошла holdout' if holdout[-1]['verdict'] == 'pass' else 'не прошла holdout'
            elif any(r.get('development_criterion_met') for r in mine):
                state = 'прошла историю, holdout не было'
            else:
                state = 'не прошла на истории' if any(r['type'] == 'run' for r in mine) else 'не запускалась'
            result.append([escape(h['hypothesis_id']), escape(h['family']), state])
    return result


def _news(rows: list[dict]) -> list[list[str]]:
    items = sorted((r for r in rows if 'title' in r), key=lambda r: r['published'] or '', reverse=True)
    result = []
    for item in items[:25]:
        title, url = escape(item['title']), item.get('url') or ''
        if url.startswith(('https://', 'http://')):
            title = f'<a href="{escape(url)}" rel="noreferrer">{title}</a>'
        result.append([escape((item['published'] or '—')[:16].replace('T', ' ')), escape(item['source']), title])
    return result


def render(journal: Path, shadows: list[Path], registries: list[Path], found: list[str], now: datetime,
           signals: Path = Path('signals.json'), premium: Path = Path('premium.json')) -> str:
    rows = _rows(journal)
    macro = {r['source']: r for r in sorted((r for r in rows if 'value' in r), key=lambda r: r['key'])}
    health = (''.join(f'<li class="bad">{escape(p)}</li>' for p in found)
              or '<li class="ok">Все сборщики и журналы работают.</li>')
    return f"""<!DOCTYPE html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta http-equiv="refresh" content="600"><title>AuraQuant</title><style>{_STYLE}</style>
<h1>AuraQuant</h1><small>Обновлено {now:%Y-%m-%d %H:%M} UTC. Только наблюдение, ордеров нет.</small>
<h2>Состояние</h2><ul>{health}</ul>
<h2>Сигналы</h2>{_signals(signals)}
<h2>Разница цен</h2>{_premium(premium, now)}
<h2>Shadow mode</h2>{_table(['Конфиг', 'Доходность', 'Позиция', 'Решение', 'Данные на'], _shadow(shadows))}
<h2>Проверенные идеи</h2>{_table(['Гипотеза', 'Семейство', 'Итог'], _hypotheses(registries))}
<h2>Макроданные</h2>{_table(['Ряд', 'Значение', 'За дату'], [[escape(n), escape(r['value']), escape(r['key'])] for n, r in sorted(macro.items())])}
<h2>Новости</h2>{_table(['Время UTC', 'Источник', 'Заголовок'], _news(rows))}
</html>
"""
