"""One local, static HTML page over the journals. Feed text is untrusted and always escaped."""

from __future__ import annotations

import json
from datetime import date, datetime
from html import escape
from pathlib import Path

from .dated import EDGE
from . import tradeview
from .paper import START, load as load_paper
from .tradeview import hint, link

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
.shell{display:grid;grid-template-columns:216px minmax(0,1fr);min-height:100vh}
nav{position:sticky;top:0;align-self:start;height:100vh;padding:22px 14px;background:#130b2e;color:#cfc6ec;display:flex;flex-direction:column;gap:4px}
nav strong{padding:0 12px 18px;font:600 21px Geologica,Inter,sans-serif;color:#f6f3ff}nav a{padding:11px 12px;border-radius:8px;text-decoration:none;color:#cfc6ec}nav a:hover{background:#271c52;color:#fff}
nav a[aria-current]{background:#33246e;color:#fff;font-weight:600}nav small{margin-top:auto;padding:12px;color:#ada2d3}
header,main{padding-inline:clamp(16px,4vw,48px)}header>*,main>*{max-width:1100px}h1,h2,.big{font-family:Geologica,Inter,sans-serif;font-weight:600;letter-spacing:-.025em}
main>section>h2:first-child{margin-top:12px}.js main>section:not(.on){display:none}h4{margin:18px 0 6px;font-size:13px;font-weight:500;color:var(--muted)}
.q{width:20px;height:20px;padding:0;border:1px solid var(--line);border-radius:50%;background:none;color:var(--muted);font:600 12px/1 inherit;cursor:pointer;vertical-align:middle;position:relative;margin-block:-2px}.q::after{content:"";position:absolute;inset:-11px}
.q:hover,.q:focus-visible{background:var(--soft);color:var(--hi);border-color:var(--hi);outline:0}
.hint{max-width:320px;margin:auto;padding:16px 18px;border:1px solid var(--line);border-radius:12px;background:var(--panel);color:var(--fg);box-shadow:0 12px 40px #0005}.hint p{margin:6px 0 0;color:var(--fg2)}
.tickets{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,440px),1fr));gap:20px}.ticket{padding:20px;border:1px solid var(--line);border-radius:14px;background:var(--panel)}
.ticket .top{padding:0;justify-content:flex-start;align-items:center}.ticket h3{font-size:22px}.result{margin-left:auto;font-size:20px;font-weight:600}
.side{padding:5px 12px;border-radius:8px;font-weight:600}.side.small{padding:2px 8px;font-size:13px}.buy{background:color-mix(in srgb,var(--ok) 16%,transparent);color:var(--ok)}.sell{background:color-mix(in srgb,var(--bad) 16%,transparent);color:var(--bad)}
.ruler{padding:34px 0 6px;position:relative}.now{position:absolute;top:8px;transform:translateX(-50%);font-size:13px;font-weight:600;white-space:nowrap}
.track{position:relative;display:flex;height:12px}.track i{height:100%}.loss{background:color-mix(in srgb,var(--bad) 38%,transparent);border-radius:6px 0 0 6px}.gain{background:color-mix(in srgb,var(--ok) 38%,transparent);border-radius:0 6px 6px 0}
.track b{position:absolute;top:-4px;width:4px;height:20px;margin-left:-2px;border-radius:2px;background:var(--fg)}.track s{position:absolute;top:0;width:2px;height:12px;margin-left:-1px;background:var(--panel)}
.levels,.facts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:8px 0 0}.levels div:nth-child(2){text-align:center}.levels div:nth-child(3){text-align:right}.levels dd{font-size:19px}
.facts{margin-top:16px;padding-top:14px;border-top:1px solid var(--line)}.links{display:flex;flex-wrap:wrap;gap:4px 18px;margin:14px 0 0}.links a{padding:6px 0;color:var(--hi)}.news{margin:0;font-size:14px}.news li{padding:4px 0}
.words{margin:14px 0 0;color:var(--fg2)}.read{padding:24px;border-radius:14px;background:var(--soft)}.read ul{margin:10px 0}.read li{padding:7px 0}.read a{color:var(--hi)}
.empty{padding:28px;border:1px dashed var(--line);border-radius:14px}.empty p{margin:6px 0 0;color:var(--fg2);max-width:62ch}.num{text-align:right;padding-right:4px}.tall{max-height:460px;overflow:auto}.tall th{position:sticky;top:0;background:var(--bg)}
.split{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);gap:24px 56px;align-items:center}.big{margin:0;font-size:64px;line-height:1.1}
.months{margin:0}.months li{display:grid;grid-template-columns:36px minmax(0,1fr) 60px;gap:12px;align-items:center;padding:4px 0}.months i{height:16px;width:var(--w);border-radius:4px}.up{margin-left:50%;background:var(--ok)}.down{margin-left:calc(50% - var(--w));background:var(--bad)}.months b{text-align:right}
.steps{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:20px 28px;margin:0;padding:0;list-style:none}.steps p{margin-top:6px;color:var(--fg2)}.terms{margin:0}.terms div{display:grid;grid-template-columns:minmax(0,200px) minmax(0,1fr);gap:4px 24px;padding:12px 0;border-top:1px solid var(--line)}.terms dt{font-size:15px;font-weight:600;color:var(--fg)}.terms dd{font-weight:400;font-size:15px;color:var(--fg2)}
@media(max-width:900px){.shell{grid-template-columns:minmax(0,1fr)}.shell{grid-template-rows:auto 1fr}nav{position:static;height:auto;flex-direction:row;align-items:center;overflow-x:auto;padding:10px 12px}nav strong{flex:none;padding:0 10px 0 4px;font-size:18px}nav a{flex:none}nav small{display:none}.steps{grid-template-columns:repeat(2,minmax(0,1fr))}.split{grid-template-columns:minmax(0,1fr)}}
@media(max-width:560px){.steps,.terms div{grid-template-columns:minmax(0,1fr)}}
@media(max-width:760px){.coins{grid-template-columns:minmax(0,1fr)}.coin dl{grid-template-columns:repeat(2,minmax(0,1fr))}}"""
_SCRIPT = """<script type="module">
const root = document.documentElement, pages = [...document.querySelectorAll('[data-page]')], links = [...document.querySelectorAll('nav a')];
root.classList.add('js');
function show() {
  const key = pages.some(p => p.dataset.page === location.hash.slice(1)) ? location.hash.slice(1) : 'today';
  for (const p of pages) p.classList.toggle('on', p.dataset.page === key);
  for (const a of links) a.hash === '#' + key ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current');
}
addEventListener('hashchange', () => { show(); scrollTo(0, 0); });
show();
for (const b of document.querySelectorAll('.q')) b.addEventListener('click', () => {
  const box = document.getElementById(b.getAttribute('popovertarget')), at = b.getBoundingClientRect();
  requestAnimationFrame(() => {
    box.style.margin = 0;
    box.style.left = Math.max(12, Math.min(innerWidth - box.offsetWidth - 12, at.left - 20)) + 'px';
    box.style.top = (at.bottom + box.offsetHeight + 16 < innerHeight ? at.bottom + 10 : Math.max(12, at.top - box.offsetHeight - 10)) + 'px';
  });
});
setTimeout(() => location.reload(), 600000);
</script>"""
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
    facts = [('Сигнал', direction.capitalize()), (f'Общий риск {hint("risk50")}', f"{last['composite_risk']:.0%}"),
             (f'Геориск {hint("geo")}', f"{last['geo_risk']:.0%}"), (f'Разница в год {hint("premium")}', best)]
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
    for item in items[:60]:
        result.append([escape((item['published'] or '—')[:16].replace('T', ' ')), escape(item['source']), link(item)])
    return result


def render(journal: Path, shadows: list[Path], registries: list[Path], found: list[str], now: datetime,
           signals: Path = Path('signals.json'), premium: Path = Path('premium.json'),
           history: Path = Path('signals-history.jsonl'), tickets: dict | None = None,
           exam: Path = Path('research/tickets'), demo: Path = Path('demo.json')) -> str:
    rows = _rows(journal)
    macro = {r['source']: r for r in sorted((r for r in rows if 'value' in r), key=lambda r: r['key'])}
    health = (''.join(f'<li class="bad">{escape(p)}</li>' for p in found)
              or '<li class="ok">Все сборщики и журналы отвечали в последние часы.</li>')
    signal_data, premium_data = _load(signals), _load(premium)
    title, reason = tradeview.headline(tickets, now)
    calm, why = _verdict(signal_data, premium_data, now)
    ideas, headlines = _hypotheses(registries), [r for r in rows if 'title' in r]
    font = Path(__file__).with_name('geologica.css')
    pages = [('today', 'Сегодня', tradeview.today(tickets, headlines, now)),
             ('trades', 'Сделки', tradeview.trades(tickets, exam)),
             ('account', 'Счёт', tradeview.demo(_load(demo)) + tradeview.account(tickets, exam, _line)),
             ('market', 'Рынок', f"""<h2>BTC и ETH: общий фон</h2>{_coins(signal_data, premium_data)}
<h2>Если следовать этому фону: второй виртуальный счёт</h2>{_paper(history)}
<h2>Разница цен: монета и фьючерс {hint('premium')}</h2><p><b>{escape(calm)}.</b> {escape(why)}</p>{_premium(premium, now)}"""),
             ('news', 'Новости', '<h2>Новости</h2>' + _table(['Время UTC', 'Источник', 'Заголовок'], _news(rows))),
             ('checks', 'Проверки', f"""<h2>Состояние системы</h2><ul>{health}</ul>
<h2>Shadow mode: старые правила на виртуальных деньгах {hint('shadow')}</h2>{_table(['Монета', 'Правило', 'Доходность', 'Решение', 'Данные на, UTC'], _shadow(shadows))}
<details><summary>Проверенные идеи из реестра: {len(ideas)}</summary>{_table(['Гипотеза', 'Семейство', 'Итог'], ideas)}</details>
<details><summary>Макроданные</summary>{_table(['Ряд', 'Значение', 'За дату'], [[escape(n), escape(r['value']), escape(r['key'])] for n, r in sorted(macro.items())])}</details>"""),
             ('help', 'Справка', tradeview.guide())]
    menu = ''.join(f'<a href="#{key}">{name}</a>' for key, name, _ in pages)
    body = ''.join(f'<section id="p-{key}" data-page="{key}">{html}</section>' for key, _, html in pages)
    trouble = f'<p class="bad">Не всё работает, подробности в разделе «Проверки».</p>' if found else ''
    return f"""<!DOCTYPE html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AuraQuant</title><style>{font.read_text(encoding='utf-8') if font.exists() else ''}{_STYLE}</style>
<div class="shell"><nav aria-label="Разделы"><strong>AuraQuant</strong>{menu}<small>Обновлено {now:%d.%m %H:%M} UTC<br>Ордеров нет, деньги виртуальные</small></nav>
<div><header><h1>{escape(title)}</h1><p>{escape(reason)}</p>{trouble}</header><main>{body}</main></div></div>
{tradeview.hints()}{_SCRIPT}
</html>
"""
