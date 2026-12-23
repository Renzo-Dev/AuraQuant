"""Carries out the daily tickets on a Bybit demo or testnet account: real order handling, no real money.

Orders can only go to those two hosts. The key is kept in a file outside the repository.
Stop and target are attached to the entry order, so they stay on the exchange when this computer is off.
"""
from __future__ import annotations

import getpass
import hashlib
import hmac
import json
import os
import subprocess
import sys
import time
from datetime import date, datetime, timezone
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from pathlib import Path
from urllib.parse import urlencode

from . import risk
from .live import SIZE
from .tickets import HOLD_DAYS, MAX_OPEN, MAX_SIZE, RISK, STOP, TARGET

# Play-money places only: where orders go, and where their prices come from. The real exchange is not among them.
PLACES = {'demo': ('https://api-demo.bybit.com', 'https://api.bybit.com'),
          'testnet': ('https://api-testnet.bybit.com', 'https://api-testnet.bybit.com')}
KEY = Path.home() / '.config/auraquant/bybit-demo.json'
LIMITS = Path('demo-limits.json')
MAX_DRIFT = 0.5        # of the ATR: a price further from the ticket's entry is a different trade
MIN_NOTIONAL = Decimal(5)
WRONG_TIME = 10002
NO_ACCESS = {401, 10003, 10004, 10005}  # the key's fault, not the trade's
DUPLICATE = 110072     # this order id was already accepted


class Refused(Exception):
    """The exchange answered and said no."""

    def __init__(self, code: int, text: str):
        super().__init__(f'{code}: {text}')
        self.code = code


def _curl(url: str, headers: dict[str, str], body: str | None) -> dict:
    """The key travels on standard input, so it never shows in the list of processes."""
    quote = lambda text: '"' + text.replace('\\', '\\\\').replace('"', '\\"') + '"'
    config = [f'url = {quote(url)}'] + [f'header = {quote(f"{k}: {v}")}' for k, v in headers.items()]
    if body is not None:
        config.append(f'data-raw = {quote(body)}')
    done = subprocess.run(['curl', '-sS', '--connect-timeout', '5', '--max-time', '15', '-w', '%{stderr}%{http_code}', '-K', '-'],
                          input='\n'.join(config).encode(), capture_output=True)
    if done.returncode:
        raise OSError(f'{url.split("?")[0]}: {done.stderr.decode(errors="replace").strip()}')
    if done.stderr.endswith(b'401'):
        raise Refused(401, 'ключ не принят')
    try:
        return json.loads(done.stdout)
    except ValueError:
        raise OSError(f'{url.split("?")[0]}: not JSON') from None


class Client:
    def __init__(self, key: str, secret: str, send=_curl, tries: int = 5, place: str = 'demo'):
        self.place, (self._orders, self._prices) = place, PLACES[place]
        self._key, self._secret, self._send, self._tries = key, secret, send, tries
        self._ahead: int | None = None  # how far this computer's clock runs ahead, ms

    def _ask(self, make) -> dict:
        for n in range(self._tries):
            try:
                answer = make()
                break
            except OSError:
                if n == self._tries - 1:
                    raise
        if answer.get('retCode') != 0:
            raise Refused(answer.get('retCode'), str(answer.get('retMsg')))
        return answer['result']

    def public(self, path: str, **params) -> dict:
        return self._ask(lambda: self._send(f'{self._prices}{path}?{urlencode(params)}', {}, None))

    def _stamp(self) -> str:
        """The exchange's time. A slow answer only makes it a little late, which the exchange accepts."""
        if self._ahead is None:
            answer = self._send(f'{self._orders}/v5/market/time', {}, None)
            self._ahead = int(time.time() * 1000) - int(answer['time'])
        return str(int(time.time() * 1000) - self._ahead)

    def _signed(self, path: str, payload: str, body: str | None) -> dict:
        try:
            return self._send_signed(path, payload, body)
        except Refused as error:
            if error.code != WRONG_TIME:
                raise
            self._ahead = None  # the clock was moved: ask again, once
            return self._send_signed(path, payload, body)

    def _send_signed(self, path: str, payload: str, body: str | None) -> dict:
        def make():
            stamp = self._stamp()
            sign = hmac.new(self._secret.encode(), f'{stamp}{self._key}10000{payload}'.encode(), hashlib.sha256).hexdigest()
            headers = {'X-BAPI-API-KEY': self._key, 'X-BAPI-TIMESTAMP': stamp, 'X-BAPI-RECV-WINDOW': '10000',
                       'X-BAPI-SIGN': sign}
            if body is None:
                return self._send(f'{self._orders}{path}?{payload}', headers, None)
            return self._send(f'{self._orders}{path}', dict(headers, **{'Content-Type': 'application/json'}), body)
        return self._ask(make)

    def get(self, path: str, **params) -> dict:
        return self._signed(path, urlencode(params), None)

    def order(self, **fields) -> None:
        """Safe to repeat: the exchange accepts each `orderLinkId` once."""
        body = json.dumps(dict(fields, category='linear', orderType='Market', positionIdx=0))
        try:
            self._signed('/v5/order/create', body, body)
        except Refused as error:
            if error.code != DUPLICATE:
                raise


def _to(value: float | Decimal, step: str, rounding) -> Decimal:
    step_ = Decimal(step)
    return (Decimal(str(value)) / step_).quantize(Decimal(1), rounding) * step_


def _text(value: Decimal) -> str:
    return format(value.normalize(), 'f')


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


def _open(client: Client, signal: dict, equity: Decimal, positions: dict, state: dict, limits, age: int) -> dict:
    """Try one ticket. Returns what to remember about it."""
    symbol, side, atr = signal['symbol'], signal['side'], signal['atr']
    if symbol in positions:
        return dict(status='skipped', why='по этой монете уже есть позиция')
    if len(positions) >= MAX_OPEN:
        return dict(status='skipped', why='уже открыто 10 позиций')
    found = client.public('/v5/market/instruments-info', category='linear', symbol=symbol)['list']
    if not found or found[0]['status'] != 'Trading':
        return dict(status='skipped', why='на Bybit нет такой монеты')
    last = float(client.public('/v5/market/tickers', category='linear', symbol=symbol)['list'][0]['lastPrice'])
    if client.place == 'testnet':  # its prices are not the market's: keep the shape of the trade at the local price
        signal, atr = dict(signal, open=last), atr * last / signal['open']
    if abs(last - signal['open']) > MAX_DRIFT * atr:
        return dict(status='skipped', why='цена ушла от входа слишком далеко', price=last)
    lot, tick = found[0]['lotSizeFilter'], found[0]['priceFilter']['tickSize']
    stop, target = signal['open'] - side * STOP * atr, signal['open'] + side * TARGET * atr
    if stop <= 0 or target <= 0:
        return dict(status='skipped', why='цель или стоп ниже нуля')
    money = float(equity)
    units = SIZE * min(RISK * money / abs(last - stop), MAX_SIZE * money / last)
    amount = _to(units, lot['qtyStep'], ROUND_DOWN)
    worth = amount * Decimal(str(last))
    if amount < Decimal(lot['minOrderQty']) or worth < max(MIN_NOTIONAL, Decimal(lot.get('minNotionalValue') or 0)):
        return dict(status='skipped', why='сделка меньше минимальной на бирже')
    account = risk.Account(equity, Decimal(state['peak']), Decimal(state['day_start']),
                           {s: p['signed'] for s, p in positions.items()}, age, state.get('halted', False))
    verdict = risk.check(limits, account, {symbol: side * worth})
    if not verdict.allowed:
        return dict(status='skipped', why='остановил контроль рисков: ' + ', '.join(verdict.reasons))
    client.order(symbol=symbol, side='Buy' if side > 0 else 'Sell', qty=_text(amount), orderLinkId=signal['id'],
                 stopLoss=_text(_to(stop, tick, ROUND_HALF_UP)), takeProfit=_text(_to(target, tick, ROUND_HALF_UP)),
                 tpslMode='Full')
    positions[symbol] = dict(signed=side * worth, size=amount, side=side)
    return dict(status='open', price=last, qty=_text(amount), stop=stop, target=target, side=side)


def _closed(client: Client, symbol: str, since: datetime, now: datetime) -> list[dict]:
    """Closed results since a moment; the exchange answers for at most seven days at a time."""
    rows, start, end = [], int(since.timestamp() * 1000), int(now.timestamp() * 1000)
    while start < end:
        stop = min(end, start + 7 * 86_400_000 - 1)
        rows += client.get('/v5/position/closed-pnl', category='linear', symbol=symbol, startTime=start, endTime=stop,
                           limit=100)['list']
        start = stop + 1
    return rows


def run(folder: Path, client: Client, now: datetime, limits) -> str:
    """Bring the demo account in line with today's journal. Touches only positions this program opened."""
    path, today = folder / 'demo.json', now.date()
    state = _read(path)
    if state.get('place', client.place) != client.place:  # another account: keep the old record, start a new one
        path.replace(folder / f'demo-{state["place"]}-{now:%Y%m%d%H%M%S}.json')
        state = {}
    state['place'] = client.place
    trades = state.setdefault('trades', {})
    save = lambda: path.write_text(json.dumps(state), encoding='utf-8')
    equity = Decimal(client.get('/v5/account/wallet-balance', accountType='UNIFIED')['list'][0]['totalEquity'])
    positions = {}
    for p in client.get('/v5/position/list', category='linear', settleCoin='USDT', limit=200)['list']:
        if Decimal(p['size']) > 0:
            side = 1 if p['side'] == 'Buy' else -1
            positions[p['symbol']] = dict(signed=side * Decimal(p['positionValue']), size=Decimal(p['size']), side=side,
                                          entry=p['avgPrice'], profit=p['unrealisedPnl'])
    state.setdefault('start', str(equity))
    state['peak'] = str(max(equity, Decimal(state.get('peak', '0'))))
    if state.get('day') != today.isoformat():
        state.update(day=today.isoformat(), day_start=str(equity))
    account = risk.Account(equity, Decimal(state['peak']), Decimal(state['day_start']), {}, 0)
    state['halted'] = state.get('halted', False) or risk.check(limits, account, {}).halt
    closed = opened = 0
    for name, trade in trades.items():
        if trade['status'] not in ('open', 'sent'):
            continue
        symbol, held = trade['symbol'], positions.get(trade['symbol'])
        if trade['status'] == 'sent' and held and held['side'] == trade['side']:
            trade['status'] = 'open'  # the answer was lost, the order was not
        if held is None or held['side'] != trade['side']:
            rows = _closed(client, symbol, datetime.fromisoformat(trade['at']), now)
            if rows:  # otherwise the entry may still be on its way; look again next time
                trade.update(status='closed', result=str(sum(Decimal(r['closedPnl']) for r in rows)), closed=now.isoformat())
                closed += 1
            elif trade['day'] != today.isoformat():
                trade.update(status='skipped', why='не удалось отправить вовремя: не было связи' if trade['status'] == 'sent'
                             else 'биржа не нашла, кто продаст или купит')
        elif (today - date.fromisoformat(trade['day'])).days >= HOLD_DAYS:
            client.order(symbol=symbol, side='Sell' if held['side'] > 0 else 'Buy', qty=_text(held['size']),
                         reduceOnly=True, orderLinkId=f'{name}-end')
        save()
    journal, live = folder / 'tickets-journal.jsonl', _read(folder / 'tickets.json')
    record = json.loads(journal.read_text(encoding='utf-8').splitlines()[-1]) if journal.exists() else {}
    if record.get('day') == today.isoformat() and not (folder / 'STOP').exists():
        age = max(0, int((now - datetime.fromisoformat(live['updated'])).total_seconds()))
        for signal in record['signals']:
            name = f'aq-{today:%y%m%d}-{signal["symbol"]}'
            if trades.get(name, {}).get('status', 'sent') != 'sent':
                continue
            known = dict(symbol=signal['symbol'], side=signal['side'], day=today.isoformat(), at=now.isoformat())
            trades[name] = dict(known, at=trades.get(name, known)['at'], status='sent')
            save()  # before the order, so that a lost answer cannot lose the trade
            try:
                outcome = _open(client, dict(signal, id=name), equity, positions, state, limits, age)
            except Refused as error:
                if error.code in NO_ACCESS:
                    raise  # the ticket stays unsent and is tried again with a better key
                outcome = dict(status='skipped', why=f'биржа отказала: {error}')
            trades[name].update(outcome)
            opened += outcome['status'] == 'open'
            save()
    state.update(equity=str(equity), updated=now.isoformat(), positions={
        s: dict(side=p['side'], size=str(p['size']), entry=p['entry'], profit=p['profit'])
        for s, p in positions.items() if 'entry' in p})
    state.setdefault('curve', {})[today.isoformat()] = str(equity)
    save()
    return f'equity {equity}, opened {opened}, closed {closed}' + (', HALTED' if state['halted'] else '')


def trial(client: Client, say, symbol: str = 'BTCUSDT', wait=time.sleep) -> bool:
    """Open the smallest possible trade with a stop and a target, look at it, and close it."""
    def held() -> dict | None:
        rows = client.get('/v5/position/list', category='linear', symbol=symbol)['list']
        return next((p for p in rows if Decimal(p['size'] or 0) > 0), None)

    def until(test) -> dict | None:
        for _ in range(8):
            found = held()
            if test(found):
                return found
            wait(1)
        raise OSError('биржа не подтвердила изменение позиции')
    if held():
        say(f'По {symbol} уже есть позиция, пробную сделку не открываю.')
        return False
    found = client.public('/v5/market/instruments-info', category='linear', symbol=symbol)['list'][0]
    last = Decimal(client.public('/v5/market/tickers', category='linear', symbol=symbol)['list'][0]['lastPrice'])
    lot, tick = found['lotSizeFilter'], found['priceFilter']['tickSize']
    amount = Decimal(lot['minOrderQty'])
    while amount * last < max(MIN_NOTIONAL, Decimal(lot.get('minNotionalValue') or 0)):
        amount += Decimal(lot['qtyStep'])
    name = f'aq-trial-{int(time.time())}'
    client.order(symbol=symbol, side='Buy', qty=_text(amount), orderLinkId=name, tpslMode='Full',
                 stopLoss=_text(_to(last * Decimal('0.95'), tick, ROUND_HALF_UP)),
                 takeProfit=_text(_to(last * Decimal('1.05'), tick, ROUND_HALF_UP)))
    try:
        position = until(lambda p: p)
        say(f'Куплено {position["size"]} {symbol} по {position["avgPrice"]}. Стоп {position["stopLoss"] or "НЕ СТОИТ"}, '
            f'цель {position["takeProfit"] or "НЕ СТОИТ"}.')
        good = bool(position['stopLoss'] and position['takeProfit'])
    finally:  # whatever happened above, leave nothing open; closing without a position is refused harmlessly
        try:
            client.order(symbol=symbol, side='Sell', qty=_text(amount), reduceOnly=True, orderLinkId=f'{name}-end')
        except Refused as error:
            say(f'Закрытие: {error}')
    until(lambda p: not p)
    say('Закрыто. ' + ('Всё работает.' if good else 'Но стоп или цель не поставились.'))
    return good


def connect(path: Path = KEY) -> Client | None:
    if not path.exists():
        return None
    if path.stat().st_mode & 0o077:
        raise ValueError(f'{path} can be read by others: chmod 600')
    values = json.loads(path.read_text(encoding='utf-8'))
    return Client(values['key'], values['secret'], place=values.get('place', 'demo'))


def add_parser(commands) -> None:
    parser = commands.add_parser('demo', help='carry out tickets on a Bybit demo account; no real money')
    parser.add_argument('--key', action='store_true', help='enter and save the demo key')
    parser.add_argument('--trial', action='store_true', help='open and close the smallest possible trade')
    parser.add_argument('--check', action='store_true', help='only show the demo balance')


def main(args) -> int:
    from .watch import DATA

    if args.key:
        key, secret = input('Demo API key: ').strip(), getpass.getpass('Demo API secret (не показывается): ').strip()
        try:
            for place in PLACES:
                try:
                    client = Client(key, secret, tries=12, place=place)
                    balance = client.get('/v5/account/wallet-balance', accountType='UNIFIED')['list'][0]['totalEquity']
                    rights = client.get('/v5/user/query-api')
                    break
                except Refused as error:
                    refused = error
            else:
                sys.stdout.write(f'Ключ не приняли ни демо-счёт, ни testnet ({refused}). Ничего не сохранено.\n')
                return 1
        except OSError:
            sys.stdout.write('Нет связи с биржей. Попробуй ещё раз через минуту. Ничего не сохранено.\n')
            return 1
        if rights.get('readOnly') or 'Order' not in rights.get('permissions', {}).get('ContractTrade', []):
            sys.stdout.write('Ключ настоящий, но торговать им нельзя: создай новый с доступом «Чтение и запись» (Read-Write) '
                             'и правами на контракты (Orders и Positions). Ничего не сохранено.\n')
            return 1
        KEY.parent.mkdir(parents=True, exist_ok=True)
        with os.fdopen(os.open(KEY, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as stream:
            json.dump(dict(key=key, secret=secret, place=place), stream)
        KEY.chmod(0o600)
        sys.stdout.write(f'Ключ работает и сохранён ({place}). На счёте {balance} USD, деньги ненастоящие.\n')
        return 0
    client = connect()
    if client is None:
        sys.stdout.write('no demo key\n')
    elif args.trial:
        try:
            return 0 if trial(client, lambda text: sys.stdout.write(text + '\n')) else 1
        except (OSError, Refused) as error:
            sys.stdout.write(f'Не получилось: {error}\nПроверь на сайте биржи, не осталась ли открытая позиция.\n')
            return 1
    elif args.check:
        sys.stdout.write(client.get('/v5/account/wallet-balance', accountType='UNIFIED')['list'][0]['totalEquity'] + '\n')
    else:
        sys.stdout.write(run(DATA, client, datetime.now(timezone.utc), risk.load_limits(LIMITS)) + '\n')
    return 0
