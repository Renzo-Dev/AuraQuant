"""Pages about the trade tickets. Everything shown is for a virtual account."""
from __future__ import annotations

import json
import math
import re
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path

from .tickets import COST, HOLD_DAYS, Trade

MONEY = 10_000  # the virtual account the shares are applied to
MONTHS = 'янв фев мар апр мая июн июл авг сен окт ноя дек'.split()
GLOSSARY = {
    'long': ('Купить (лонг)', 'Сделка зарабатывает, если цена растёт, и теряет, если падает.'),
    'short': ('Продать (шорт)', 'Сделка зарабатывает, если цена падает, и теряет, если растёт. Монету иметь не нужно: это делается фьючерсом.'),
    'entry': ('Вход', 'Цена, по которой открыта сделка: цена в 00:00 UTC, это 03:00 по Москве. Чем позже войти, тем хуже: на истории 2021–2025 вход на день позже съедал почти всю прибыль.'),
    'stop': ('Стоп', 'Цена, на которой сделку закрывают с убытком, чтобы он не рос. Его ставят сразу при входе и не отодвигают.'),
    'target': ('Цель', 'Цена, на которой сделку закрывают с прибылью. Она в полтора раза дальше от входа, чем стоп.'),
    'size': ('Размер', 'На какую сумму открыта позиция при счёте 10 000 $. Подобран так, чтобы на стопе потерять около 50 $.'),
    'risk': ('Риск', 'Сколько примерно потеряет счёт, если сработает стоп. Полпроцента счёта на сделку, до комиссий.'),
    'days': ('Срок', 'Если за 10 дней цена не дошла ни до стопа, ни до цели, сделку закрывают по текущей цене.'),
    'drawdown': ('Просадка', 'Насколько счёт опускался от своего максимума. 11% значит, что из 10 000 $ в худший момент оставалось 8 900 $.'),
    'winners': ('Доля прибыльных', 'Сколько сделок закрыто в плюс. Около половины здесь нормально: прибыльные сделки больше убыточных.'),
    'bybit': ('Bybit и Binance', 'Правило считается по ценам Binance, на них оно проверено. На Bybit цены почти такие же, разница обычно в сотых долях процента.'),
    'demo': ('Демо-счёт', 'Настоящая биржа Bybit с ненастоящими деньгами. Система сама открывает там сделки, ставит стоп и цель и закрывает их по сроку.'),
    'exam': ('Экзамен 2026', 'Правило записали заранее и один раз проверили на годе, которого оно не видело. Это не обещание: будущее может отличаться.'),
    'risk50': ('Риск рынка', '50% означает обычный уровень за последний год, выше значит тревожнее. Общий риск собран из четырёх рядов: геополитика, неопределённость экономической политики, страх на бирже акций и курс доллара.'),
    'geo': ('Геориск', 'Как много газеты пишут о войнах и угрозах по сравнению с последним годом.'),
    'premium': ('Разница цен', 'Насколько фьючерс дороже монеты. Если купить монету и продать фьючерс, разница остаётся тебе, когда срок закончится.'),
    'shadow': ('Shadow mode', 'Правила работают на виртуальных деньгах и записывают каждое решение. Так видно, как они ведут себя на новых днях.'),
}
COINS = {'BTC': 'bitcoin|btc', 'ETH': 'ethereum|ether|eth', 'SOL': 'solana|sol', 'XRP': 'xrp|ripple', 'DOGE': 'dogecoin|doge',
         'ZEC': 'zcash|zec', 'BNB': 'bnb|binance coin', 'ADA': 'cardano|ada', 'LINK': 'chainlink', 'NEAR': 'near protocol',
         'UNI': 'uniswap', 'SUI': 'sui', 'HYPE': 'hyperliquid|hype token', 'PEPE': 'pepe', 'ENA': 'ethena', 'AVAX': 'avalanche|avax',
         'LTC': 'litecoin', 'BCH': 'bitcoin cash', 'TRX': 'tron', 'XLM': 'stellar', 'DOT': 'polkadot', 'TON': 'toncoin'}


def hint(key: str) -> str:
    return f'<button class="q" type="button" popovertarget="h-{key}" aria-label="Подсказка: {GLOSSARY[key][0]}">?</button>'


def hints() -> str:
    return ''.join(f'<div popover id="h-{k}" class="hint"><b>{t}</b><p>{x}</p></div>' for k, (t, x) in GLOSSARY.items())


def coin(symbol: str) -> str:
    return re.sub(r'^10+(?=[A-Z])', '', symbol.removesuffix('USDT'))


def price(value: float) -> str:
    digits = 0 if value >= 10_000 else 2 if value >= 10 else 4 if value >= 0.1 else 3 - math.floor(math.log10(value))
    return f'{value:,.{digits}f}'.replace(',', '\u00a0').replace('.', ',')


def dollars(value: float, sign: bool = False) -> str:
    text = f'{abs(value):,.0f}'.replace(',', '\u00a0')
    minus = '−' if round(value) < 0 else '+' if sign and round(value) > 0 else ''
    return f'{minus}{text}\u00a0$'


def percent(value: float, sign: bool = False, digits: int = 1) -> str:
    text = f'{value:+.{digits}%}' if sign else f'{value:.{digits}%}'
    return text.replace('.', ',').replace('-', '−')


def day(value: date) -> str:
    return f'{value.day}\u00a0{MONTHS[value.month - 1]}'


def _tone(value: float) -> str:
    return 'ok' if value > 0 else 'bad' if value < 0 else ''


def now_result(trade: Trade, last: float) -> float:
    """What the virtual account would have if the trade were closed at `last`, in dollars."""
    return MONEY * (trade.result + trade.side * trade.units * (last - trade.entry) - trade.units * last * COST)


def news_about(symbol: str, news: list[dict], now: datetime) -> list[dict]:
    name = coin(symbol)
    words = re.compile(rf'\b(?:{COINS.get(name, re.escape(name.lower()) if len(name) > 3 else "(?!)")})\b', re.I)
    since = (now - timedelta(days=3)).isoformat()[:19]
    found = [n for n in news if (n['published'] or '') >= since and words.search(n['title'])]
    return sorted(found, key=lambda n: n['published'], reverse=True)[:3]


def link(item: dict) -> str:
    title, url = escape(item['title']), item.get('url') or ''
    return f'<a href="{escape(url)}" rel="noreferrer" target="_blank">{title}</a>' if url.startswith(('https://', 'http://')) else title


def _ruler(trade: Trade, last: float) -> str:
    """Stop on the left and target on the right, whichever way the trade goes."""
    at = lambda x: min(100.0, max(0.0, (x - trade.stop) / (trade.target - trade.stop) * 100))
    entry, here = at(trade.entry), at(last)
    return (f'<div class="ruler" role="img" aria-label="Цена сейчас {price(last)}, стоп {price(trade.stop)}, цель {price(trade.target)}">'
            f'<div class="now" style="left:{min(88, max(12, here)):.1f}%">сейчас {price(last)}</div>'
            f'<div class="track"><i class="loss" style="width:{entry:.1f}%"></i><i class="gain" style="width:{100 - entry:.1f}%"></i>'
            f'<b style="left:{here:.1f}%"></b><s style="left:{entry:.1f}%"></s></div></div>')


def _ticket(trade: Trade, data: dict, news: list[dict], now: datetime) -> str:
    last, buy = data['price'][trade.symbol], trade.side > 0
    size, result = trade.units * trade.entry * MONEY, now_result(trade, last)
    left = HOLD_DAYS - (data['updated'].date() - trade.opened).days
    bybit = (data['bybit'] or {}).get(trade.symbol)
    there = price(bybit) if bybit else 'нет данных' if data['bybit'] is None else 'нет такой монеты'
    about = news_about(trade.symbol, news, now)
    aim = trade.units * abs(trade.target - trade.entry) * MONEY
    words = (f'{"Покупаем" if buy else "Продаём"} {escape(coin(trade.symbol))} на {dollars(size)}. Если цена {"упадёт" if buy else "вырастет"} до '
             f'{price(trade.stop)}, теряем около {dollars(trade.risk * MONEY)}. Если {"вырастет" if buy else "упадёт"} до {price(trade.target)}, '
             f'получаем около {dollars(aim)}.')
    listed = ''.join(f'<li>{link(n)} <small>{escape(n["source"])}</small></li>' for n in about) or '<li><small>За три дня новостей об этой монете не было.</small></li>'
    charts = (f'<a href="https://www.binance.com/en/futures/{trade.symbol}" rel="noreferrer" target="_blank">График Binance</a>'
              + (f'<a href="https://www.bybit.com/trade/usdt/{trade.symbol}" rel="noreferrer" target="_blank">График Bybit</a>' if bybit else ''))
    return f"""<article class="ticket"><div class="top"><span class="side {'buy' if buy else 'sell'}">{'Купить' if buy else 'Продать'}</span>
<h3>{escape(coin(trade.symbol))}</h3>{hint('long' if buy else 'short')}<span class="result {_tone(result)}">{dollars(result, True)} <small>сейчас</small></span></div>
<p class="words">{words}</p>
{_ruler(trade, last)}
<dl class="levels"><div><dt>Стоп {hint('stop')}</dt><dd class="bad">{price(trade.stop)}</dd></div><div><dt>Вход {hint('entry')}</dt><dd>{price(trade.entry)}</dd></div>
<div><dt>Цель {hint('target')}</dt><dd class="ok">{price(trade.target)}</dd></div></dl>
<dl class="facts"><div><dt>Размер {hint('size')}</dt><dd>{dollars(size)}</dd></div><div><dt>Риск {hint('risk')}</dt><dd>{dollars(trade.risk * MONEY)}</dd></div>
<div><dt>Открыта</dt><dd>{day(trade.opened)}</dd></div><div><dt>Срок {hint('days')}</dt><dd>ещё {max(0, left)} дн.</dd></div>
<div><dt>Цена Binance</dt><dd>{price(last)}</dd></div><div><dt>Цена Bybit {hint('bybit')}</dt><dd>{there}</dd></div></dl>
<p class="links">{charts}</p><h4>Новости о монете</h4><ul class="news">{listed}</ul></article>"""


def headline(data: dict | None, now: datetime) -> tuple[str, str]:
    if data is None:
        return 'Сделок пока нет', 'Система ещё не загрузила цены. Она пробует каждый час.'
    if data['updated'].date() != now.date():
        return 'Цены за сегодня ещё не пришли', 'Ниже последнее, что есть. Система пробует каждый час.'
    count = sum(t.opened == now.date() for t in data['open'] + data['closed'])
    title = 'Сегодня новых сделок нет' if not count else f'Новых сделок сегодня: {count}'
    return title, f'Открыто сейчас: {len(data["open"])}. Всё на виртуальные 10 000 $: правило прошло проверку на 2026 годе, но на новых днях себя ещё не показало.'


def today(data: dict | None, news: list[dict], now: datetime) -> str:
    if data is None:
        return '<p>Пока пусто.</p>'
    fresh = [t for t in data['open'] if t.opened == data['updated'].date()]
    older = [t for t in data['open'] if t not in fresh]
    cards = lambda trades, extra='': f'<div class="tickets">{"".join(_ticket(t, data, news, now) for t in trades)}{extra}</div>'
    help_ = ('<aside class="read"><h3>Как читать сделку</h3><ul><li><b>Полоска</b> показывает, где цена сейчас: слева стоп, справа цель, черта посередине — вход.</li>'
             '<li><b>Сумма справа вверху</b> — прибыль или убыток, если закрыть сделку прямо сейчас.</li>'
             '<li><b>Знак вопроса</b> объясняет слово рядом с ним.</li>'
             '<li><b>Не догоняй цену.</b> Если она уже ушла от входа, это другая сделка, и расчёт к ней не относится.</li></ul><p><a href="#help">Вся справка</a></p></aside>')
    watched = ', '.join(escape(coin(s)) for s in data['coins'])
    return ((f'<h2>Новые сделки за {day(data["updated"].date())}</h2>{cards(fresh, help_)}' if fresh else
             '<div class="empty"><h3>Новых сделок сегодня нет</h3><p>Ни одна из 20 монет не вышла за свой диапазон последних 20 дней. Это нормально, бывают дни без сделок.</p></div>')
            + (f'<h2>Открыты раньше</h2>{cards(older)}' if older else '')
            + f'<details><summary>За какими монетами система следит в этом месяце</summary><p>{watched}. Это 20 самых торгуемых монет, список обновляется в начале месяца.</p></details>')


def _closed_table(rows: list[tuple]) -> str:
    body = ''.join(f'<tr><td>{escape(coin(s))}</td><td><span class="side small {"buy" if side > 0 else "sell"}">{"Купить" if side > 0 else "Продать"}</span></td>'
                   f'<td>{day(a)} – {day(b)}</td><td>{price(entry)} → {price(out)}</td><td class="num {_tone(r)}">{dollars(r * MONEY, True)}</td></tr>'
                   for s, side, a, b, entry, out, r in rows)
    return f'<div class="scroll tall"><table><tr><th>Монета</th><th>Сделка</th><th>Даты</th><th>Вход → выход</th><th class="num">Итог</th></tr>{body}</table></div>'


def trades(data: dict | None, exam: Path) -> str:
    closed = [(t.symbol, t.side, t.opened, t.closed, t.entry, t.exit, t.result) for t in reversed(data['closed'])] if data else []
    page = '<h2>Закрытые сделки</h2>' + (_closed_table(closed) if closed else
           '<div class="empty"><h3>Закрытых сделок ещё нет</h3><p>Счёт начал работу 23 декабря 2026 года. Здесь будут все сделки, и прибыльные, и убыточные.</p></div>')
    if (exam / 'exam-trades.json').exists():
        rows = [(s, side, date.fromisoformat(a), date.fromisoformat(b), entry, out, r)
                for s, side, a, b, entry, out, r in json.loads((exam / 'exam-trades.json').read_text())]
        page += (f'<h2>Все {len(rows)} сделки экзамена 2026 {hint("exam")}</h2><p>Январь – ноябрь 2026, расчёт на истории с комиссиями. '
                 f'В плюс закрылось {sum(r[-1] > 0 for r in rows)}, в минус {sum(r[-1] <= 0 for r in rows)}.</p>' + _closed_table(rows[::-1]))
    return page


def account(data: dict | None, exam: Path, line) -> str:
    page = ''
    if data:
        curve, closed = [v * MONEY for _, v in data['curve']], data['closed']
        peak, fall = float(MONEY), 0.0
        for value in curve:
            peak = max(peak, value)
            fall = max(fall, 1 - value / peak)
        wins = f'{sum(t.result > 0 for t in closed)} из {len(closed)}' if closed else '—'
        facts = [('Сейчас на счёте', dollars(curve[-1])), ('Прибыль', f'<span class="{_tone(round(curve[-1] - MONEY))}">{dollars(curve[-1] - MONEY, True)}</span>'),
                 (f'Просадка {hint("drawdown")}', percent(fall)), (f'В плюс {hint("winners")}', wins)]
        page = ('<h2>Виртуальный счёт</h2><section class="coin">' + (line(curve) if len(curve) > 2 else '') + '<dl>'
                + ''.join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in facts) + '</dl></section>'
                f'<p class="note">Старт 23 декабря 2026 года с 10 000 $, прошло дней: {len(curve)}. Комиссии и funding учтены. Счёт считает, что сделка открыта ровно в 00:00 UTC.</p>')
    if (exam / 'exam-2026.json').exists():
        e = json.loads((exam / 'exam-2026.json').read_text())
        top = max(abs(v) for v in e['months'].values())
        bars = ''.join(f'<li><span>{MONTHS[int(m[5:]) - 1].replace("мая", "май")}</span><i class="{"up" if v > 0 else "down"}" style="--w:{abs(v) / top * 50:.1f}%"></i><b class="{_tone(v)}">{percent(v, True)}</b></li>'
                       for m, v in e['months'].items())
        page += (f'<h2>Как правило прошло 2026 год {hint("exam")}</h2><div class="split"><ul class="months">{bars}</ul>'
                 f'<div><p class="big ok">{percent(e["total"], True)}</p><p>за январь – ноябрь после комиссий. Худшая просадка {percent(e["max_drawdown"])}, прибыльных сделок {e["winners"]:.0%}.</p>'
                 '<p>Убыточными были 5 месяцев из 11, а самая длинная серия без прибыли — 18 сделок подряд. Почти весь доход дали продажи: рынок падал.</p>'
                 '<p class="warn">Везение не исключено: примерно одна случайная стратегия из 13 сработала не хуже.</p></div></div>')
    return page or '<p>Пока пусто.</p>'


def demo(state: dict) -> str:
    name = 'Bybit testnet' if state.get('place') == 'testnet' else 'Демо-счёт Bybit'
    title = f'<h2>{name}: автоторговля {hint("demo")}</h2>'
    if not state:
        return title + ('<div class="empty"><h3>Ещё не подключён</h3><p>Система готова сама открывать и закрывать сделки на демо-счёте Bybit или на testnet. '
                        'Для этого нужен ключ оттуда. Настоящих денег здесь нет и не будет.</p></div>')
    equity, start = float(state['equity']), float(state['start'])
    money = list(state['trades'].values())
    done = [t for t in money if t['status'] == 'closed']
    facts = [('Сейчас на счёте', dollars(equity)), ('Прибыль', f'<span class="{_tone(round(equity - start))}">{dollars(equity - start, True)}</span>'),
             ('Открыто', str(len(state['positions']))), ('Закрыто в плюс', f'{sum(float(t["result"]) > 0 for t in done)} из {len(done)}' if done else '—')]
    page = title + '<section class="coin"><dl>' + ''.join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in facts) + '</dl></section>'
    if state.get('place') == 'testnet':
        page += '<p class="warn">Цены на testnet ненастоящие. Здесь видно, как система открывает и закрывает сделки, но прибыль и убыток ничего не значат.</p>'
    if state.get('halted'):
        page += '<p class="bad">Новые сделки остановлены: счёт упал на 20% от максимума. Включить снова может только человек.</p>'
    names = {'open': 'открыта', 'sent': 'отправляется', 'closed': 'закрыта', 'skipped': 'пропущена'}
    rows = ''.join(f'<tr><td>{escape(coin(t["symbol"]))}</td><td>{"Купить" if t["side"] > 0 else "Продать"}</td><td>{day(date.fromisoformat(t["day"]))}</td>'
                   f'<td>{names[t["status"]]}</td><td>{escape(t["why"]) if t["status"] == "skipped" else dollars(float(t["result"]), True) if t["status"] == "closed" else ""}</td></tr>'
                   for t in reversed(money[-40:]))
    return page + (f'<div class="scroll"><table><tr><th>Монета</th><th>Сделка</th><th>День</th><th>Состояние</th><th>Итог или причина</th></tr>{rows}</table></div>' if rows else '')


def guide() -> str:
    terms = ''.join(f'<div><dt>{t}</dt><dd>{x}</dd></div>' for t, x in GLOSSARY.values())
    return f"""<h2>Как этим пользоваться</h2><ol class="steps">
<li><h3>Открой «Сегодня»</h3><p>Там сделки: что купить или продать, где вход, стоп и цель. Полоска показывает, ближе ли цена к стопу или к цели.</p></li>
<li><h3>Непонятное слово</h3><p>Нажми на знак вопроса рядом с ним, и появится объяснение.</p></li>
<li><h3>Следи за счётом</h3><p>Раздел «Счёт» показывает, что стало бы с 10 000 $. Убыточные сделки видны в разделе «Сделки», их никто не прячет.</p></li>
<li><h3>Не спеши с деньгами</h3><p>Система ничего не покупает сама. Сначала посмотри хотя бы несколько месяцев, как правило ведёт себя на новых днях.</p></li></ol>
<h2>Откуда берутся сделки</h2><p>Каждый день в 00:00 UTC система смотрит на 20 самых торгуемых монет. Если монета закрылась выше максимума последних 20 дней, правило покупает, если ниже минимума, продаёт. Новости на решение не влияют, они стоят рядом для тебя.</p>
<h2>Словарь</h2><dl class="terms">{terms}</dl>"""
