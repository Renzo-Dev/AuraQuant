"""One local, static HTML page over the journals. Feed text is untrusted and always escaped."""

from __future__ import annotations

import json
from datetime import date, datetime
from html import escape
from pathlib import Path

from .dated import EDGE
from .paper import START, load as load_paper

_STYLE = """:root{color-scheme:dark;--bg:#0b0e16;--panel:#141824;--line:#2a3042;--fg:#f3f5ff;--fg2:#c4cce0;--muted:#a4aec6;--hi:#bcaaff;--soft:#292444;--ok:#50dfb2;--warn:#f6bf69;--bad:#ff8897}
@media(prefers-color-scheme:light){:root{color-scheme:light;--bg:#fff;--panel:#fff;--line:#dfe3ee;--fg:#171b30;--fg2:#36405c;--muted:#55607a;--hi:#5937b9;--soft:#eee9ff;--ok:#076647;--warn:#884d05;--bad:#aa2540}}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 Inter,system-ui,sans-serif;font-variant-numeric:tabular-nums}
header,main{padding-inline:max(16px,calc(50vw - 540px))}header{background:#130b2e;color:#f6f3ff;padding-block:28px 32px}
header p{margin:0;color:#cfc6ec;max-width:70ch}h1{margin:14px 0 10px;font-size:clamp(26px,4vw,40px);line-height:1.1;letter-spacing:-.03em}
main{padding-block:28px 64px}h2{margin:44px 0 12px;font-size:20px}h3{margin:0;font-size:18px}p{margin:0 0 12px}
small,.note{font-size:13px;color:var(--muted)}a{color:inherit;text-underline-offset:3px}a:hover{color:var(--hi)}
.coins{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px}.coin{border:1px solid var(--line);border-radius:12px;background:var(--panel);overflow:hidden}
.top{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:baseline;justify-content:space-between;padding:18px 20px 4px}.top b{font-size:26px}
.coin svg{display:block;width:100%;height:120px}.coin dl{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));margin:0;border-top:1px solid var(--line)}
.coin dl div{padding:12px 8px 14px 20px}dt{font-size:13px;color:var(--muted)}dd{margin:0;font-size:17px;font-weight:600}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:9px 16px 9px 0;border-bottom:1px solid var(--line)}th{font-size:13px;font-weight:500;color:var(--muted)}
th,td:not(:last-child){white-space:nowrap}.bad{color:var(--bad)}.ok{color:var(--ok)}.warn{color:var(--warn)}header .bad{color:#ff93a1}header .ok{color:#5fe3b9}ul{margin:12px 0 0;padding:0;list-style:none}
details{margin-top:28px;border-top:1px solid var(--line)}summary{padding:14px 0;min-height:44px;font-size:17px;font-weight:600;cursor:pointer}summary:focus-visible,a:focus-visible{outline:2px solid var(--hi);outline-offset:2px}
@media(max-width:760px){.coins{grid-template-columns:minmax(0,1fr)}.coin dl{grid-template-columns:repeat(2,minmax(0,1fr))}}"""
_RULES = {'carry-always': 'Carry, всегда в сделке', 'carry-filter-9': 'Carry с фильтром', 'tsmom-28d': 'Тренд за 28 дней'}
_ACTIONS = {'ENTER': 'войти', 'EXIT': 'выйти', 'HOLD': 'держать', 'STAY_OUT': 'не входить', 'SHORT': 'шорт', 'LONG': 'лонг'}


def _rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()] if path.exists() else []


def _table(head: list[str], rows: list[list[str]]) -> str:
    """Cells must already be safe HTML."""
    if not rows:
        return '<p>Пока пусто.</p>'
    cells = lambda tag, row: ''.join(f'<{tag}>{c}</{tag}>' for c in row)
    return f"<div class=scroll><table><tr>{cells('th', head)}</tr>{''.join(f'<tr>{cells(chr(116) + chr(100), r)}</tr>' for r in rows)}</table></div>"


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
            coin, _, rule = name.partition('/')
            action = decisions[-1]['action'] if decisions else '—'
            result.append([escape(coin), escape(_RULES.get(rule, rule)), f"{float(last['total_return']):+.2%}",
                           escape(_ACTIONS.get(action, action)), escape(last['as_of'][:16].replace('T', ' '))])
    return result


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


def _line(prices: list[float]) -> str:
    low, high = min(prices), max(prices)
    points = ' '.join(f'{i * 500 / max(1, len(prices) - 1):.1f},{108 - (v - low) / ((high - low) or 1) * 88:.1f}'
                      for i, v in enumerate(prices))
    return (f'<svg viewBox="0 0 500 120" preserveAspectRatio="none" role="img" aria-label="Цена: от {low:.0f} до {high:.0f}">'
            f'<polygon points="0,120 {points} 500,120" fill="var(--soft)"/><polyline points="{points}" fill="none" '
            'stroke="var(--hi)" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>')


def _card(symbol: str, last: dict, rows: list[dict], best: str, direction: str) -> str:
    price = f"{float(last['price']):,.0f}".replace(',', '\u00a0')
    facts = [('Сигнал', direction.capitalize()), ('Общий риск', f"{last['composite_risk']:.0%}"),
             ('Геориск', f"{last['geo_risk']:.0%}"), ('Разница в год', best)]
    return (f'<section class="coin"><div class="top"><h3>{escape(symbol.removesuffix("USDT"))}</h3><b>{price} $</b></div>'
            + _line([float(r['price']) for r in rows])
            + '<dl>' + ''.join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in facts) + '</dl></section>')


def _coins(signals: dict, premium: dict) -> str:
    if not signals:
        return '<p>Пока пусто.</p>'
    from .signals import NAMES

    cards = []
    for symbol, rows in signals['symbols'].items():
        last = rows[-1]
        found = [r for r in premium.get('rows', []) if r['symbol'] == symbol]
        best = f"{max(r['yearly'] for r in found):+.1%}" if found else '—'
        cards.append(_card(symbol, last, rows, best, NAMES[last['composite']]))
    return (f'<div class="coins">{"".join(cards)}</div><p class="note" style="margin-top:12px">Сигнал на {escape(signals["day"])}, '
            'цена на конец предыдущего дня, график за последние недели. Риск 50% — обычный уровень за год. Лонг: цена растёт и риск ниже 50%. '
            'Шорт: цена падает и риск выше 50%. <b class="warn">Прибыльность сигнала не доказана.</b></p>')


def _verdict(signals: dict, premium: dict, now: datetime) -> tuple[str, str]:
    """Headline and one explanation. Nothing here has passed its tests, so nothing here advises a trade."""
    today = now.date().isoformat()
    large = sorted({r['symbol'].removesuffix('USDT') for r in premium.get('rows', []) if r['large']})
    if signals.get('day') != today or premium.get('day') != today:
        return 'Данные за сегодня ещё не пришли', 'Ниже последние, которые есть. Система попробует снова в течение часа.'
    if large:
        return (f'Большая разница цен: {", ".join(large)}',
                'Это подсказка посмотреть внимательнее, а не совет входить: способ не прошёл проверку.')
    return ('Сегодня делать ничего не нужно',
            'Разница цен маленькая, а сигналы лонг и шорт не доказаны, поэтому торговать по ним на реальные деньги не стоит.')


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


def _paper(path: Path) -> str:
    state = load_paper(path)
    if not state['curve']:
        return '<p>Пока пусто.</p>'
    day, value, holding = state['curve'][-1]
    days = len(state['curve'])
    money = lambda x: f'{x:,.0f}'.replace(',', '\u00a0') + ' $'
    tone = 'ok' if value > START else 'bad' if value < START else 'fg'
    facts = [('По сигналам', f'<span class="{tone}">{money(value)}</span>'), ('Просто держать монеты', money(holding)),
             ('Худшая просадка', f"{state['drawdown']:.1%}"), ('Дней / сделок', f"{days} / {state['trades']}")]
    note = ('Первая сделка будет по цене следующего дня. ' if days == 1 else '')
    return ('<section class="coin">' + (_line([v for _, v, _ in state['curve']]) if days > 2 else '')
            + '<dl>' + ''.join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in facts) + '</dl></section>'
            + f'<p class="note" style="margin-top:12px">Старт {money(START)}, данные на {escape(day)}. {note}Каждый сигнал исполняется по цене '
              'следующего дня, комиссии учтены. В сделке лишь часть денег, поэтому изменения небольшие. '
              '<b class="warn">До 22 декабря 2027 года выводов не делаем: короткий результат может быть везением.</b></p>')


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
           signals: Path = Path('signals.json'), premium: Path = Path('premium.json'),
           history: Path = Path('signals-history.jsonl')) -> str:
    rows = _rows(journal)
    macro = {r['source']: r for r in sorted((r for r in rows if 'value' in r), key=lambda r: r['key'])}
    health = (''.join(f'<li class="bad">{escape(p)}</li>' for p in found)
              or '<li class="ok">Все сборщики и журналы отвечали в последние часы.</li>')
    signal_data, premium_data = _load(signals), _load(premium)
    title, reason = _verdict(signal_data, premium_data, now)
    ideas = _hypotheses(registries)
    return f"""<!DOCTYPE html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="600"><title>AuraQuant</title><style>{_STYLE}</style>
<header><p>AuraQuant, обновлено {now:%Y-%m-%d %H:%M} UTC. Только наблюдение, ордеров нет.</p>
<h1>{escape(title)}</h1><p>{escape(reason)}</p><ul>{health}</ul></header>
<main>{_coins(signal_data, premium_data)}
<h2>Если бы ты следовал сигналам: виртуальный счёт</h2>{_paper(history)}
<h2>Разница цен: монета и фьючерс</h2>{_premium(premium, now)}
<h2>Shadow mode: правила на виртуальных деньгах</h2>{_table(['Монета', 'Правило', 'Доходность', 'Решение', 'Данные на, UTC'], _shadow(shadows))}
<h2>Новости</h2>{_table(['Время UTC', 'Источник', 'Заголовок'], _news(rows))}
<details><summary>Макроданные</summary>{_table(['Ряд', 'Значение', 'За дату'], [[escape(n), escape(r['value']), escape(r['key'])] for n, r in sorted(macro.items())])}</details>
<details><summary>Проверенные идеи из реестра: {len(ideas)}</summary>{_table(['Гипотеза', 'Семейство', 'Итог'], ideas)}</details>
</main></html>
"""
