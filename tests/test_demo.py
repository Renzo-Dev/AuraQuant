import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from auraquant import demo, risk
from auraquant.dashboard import render

NOW = datetime(2026, 12, 24, 0, 5, tzinfo=timezone.utc)
LIMITS = risk.load_limits(Path(__file__).parents[1] / 'demo-limits.json')


class Bybit:
    def __init__(self, price=100.0, equity='10000'):
        self.price, self.equity, self.positions, self.orders, self.pnl = price, equity, {}, {}, []
        self.lose, self.hosts, self.clock = 0, set(), 0

    def __call__(self, url, headers, body):
        where, ok = urlparse(url), lambda result: dict(retCode=0, retMsg='OK', result=result)
        server = int(time.time() * 1000) + self.clock
        if 'market/time' in where.path:
            return dict(ok({}), time=server)
        if headers and not -1000 < server - int(headers['X-BAPI-TIMESTAMP']) < 10_000:
            return dict(retCode=10002, retMsg='timestamp')
        if headers:
            self.hosts.add(where.netloc)
            text = headers['X-BAPI-TIMESTAMP'] + 'k' + '10000' + (body if body is not None else where.query)
            assert headers['X-BAPI-SIGN'] == hmac.new(b's', text.encode(), hashlib.sha256).hexdigest()
        if 'wallet' in where.path:
            return ok(dict(list=[dict(totalEquity=self.equity)]))
        if 'position/list' in where.path:
            return ok(dict(list=list(self.positions.values())))
        if 'closed-pnl' in where.path:
            asked = parse_qs(where.query)
            assert int(asked['endTime'][0]) - int(asked['startTime'][0]) <= 7 * 86_400_000
            return ok(dict(list=self.pnl))
        if 'instruments' in where.path:
            return ok(dict(list=[dict(status='Trading', lotSizeFilter=dict(qtyStep='0.1', minOrderQty='0.1', minNotionalValue='5'),
                                      priceFilter=dict(tickSize='0.05'))]))
        if 'tickers' in where.path:
            return ok(dict(list=[dict(lastPrice=str(self.price))]))
        order = json.loads(body)
        if order['orderLinkId'] in self.orders:
            return dict(retCode=demo.DUPLICATE, retMsg='duplicate')
        self.orders[order['orderLinkId']] = order
        if order.get('reduceOnly'):
            del self.positions[order['symbol']]
        else:
            self.positions[order['symbol']] = dict(symbol=order['symbol'], side=order['side'], size=order['qty'], avgPrice=str(self.price), stopLoss=order.get('stopLoss', ''), takeProfit=order.get('takeProfit', ''),
                                                   positionValue=str(float(order['qty']) * self.price), unrealisedPnl='0')
        if self.lose:
            self.lose -= 1
            raise OSError('answer lost')
        return ok({})


@pytest.fixture
def folder(tmp_path):
    write(tmp_path, NOW)
    return tmp_path


def write(folder, now, side=1, signals=None):
    signals = [dict(symbol='AAAUSDT', side=side, atr=5.0, open=100.0, seen=100.0)] if signals is None else signals
    (folder / 'tickets-journal.jsonl').write_text(json.dumps(dict(day=now.date().isoformat(), signals=signals)) + '\n')
    (folder / 'tickets.json').write_text(json.dumps(dict(updated=now.isoformat())))


def run(folder, bybit, now=NOW, tries=3):
    said = demo.run(folder, demo.Client('k', 's', bybit, tries), now, LIMITS)
    return said, json.loads((folder / 'demo.json').read_text())


def test_ticket_becomes_one_order_with_stop_and_target(folder):
    bybit = Bybit()
    run(folder, bybit), run(folder, bybit)
    (name, order), = bybit.orders.items()
    assert name == 'aq-261224-AAAUSDT' and len(name) <= 36
    assert (order['side'], order['qty'], order['stopLoss'], order['takeProfit']) == ('Buy', '5', '90', '115')
    assert float(order['qty']) * 10 == 50  # half a percent of the account at the stop
    assert bybit.hosts == {'api-demo.bybit.com'}


def test_wrong_clock_is_corrected(folder):
    bybit = Bybit()
    bybit.clock = -14_000
    client = demo.Client('k', 's', bybit, 1)
    client.get('/v5/account/wallet-balance')
    bybit.clock = 60_000
    client.get('/v5/account/wallet-balance')


def test_sell_is_the_mirror(folder):
    write(folder, NOW, side=-1)
    bybit = Bybit()
    run(folder, bybit)
    order, = bybit.orders.values()
    assert (order['side'], order['stopLoss'], order['takeProfit']) == ('Sell', '110', '85')


def test_lost_answers_never_double_or_forget_a_trade(folder):
    bybit = Bybit()
    bybit.lose = 1
    _, state = run(folder, bybit)
    assert len(bybit.orders) == 1 and state['trades']['aq-261224-AAAUSDT']['status'] == 'open'
    other = Bybit()
    other.lose = 9
    (folder / 'demo.json').unlink()
    with pytest.raises(OSError):
        run(folder, other, tries=1)
    assert json.loads((folder / 'demo.json').read_text())['trades']['aq-261224-AAAUSDT']['status'] == 'sent'
    other.lose = 0
    _, state = run(folder, other)
    assert len(other.orders) == 1 and state['trades']['aq-261224-AAAUSDT']['status'] == 'open'


@pytest.mark.parametrize('change, why', [
    (dict(price=103.0), 'слишком далеко'), (dict(equity='30'), 'меньше минимальной')])
def test_reasons_to_skip(folder, change, why):
    bybit = Bybit(**change)
    _, state = run(folder, bybit)
    assert not bybit.orders and why in state['trades']['aq-261224-AAAUSDT']['why']


def test_foreign_position_and_stop_file_are_respected(folder):
    bybit = Bybit()
    mine = dict(symbol='AAAUSDT', side='Buy', size='1', avgPrice='90', positionValue='100', unrealisedPnl='0')
    bybit.positions['AAAUSDT'] = mine
    run(folder, bybit), run(folder, bybit, NOW + timedelta(days=30))
    assert not bybit.orders and bybit.positions['AAAUSDT'] == mine
    (folder / 'demo.json').unlink()
    (folder / 'STOP').touch()
    empty = Bybit()
    run(folder, empty)
    assert not empty.orders


def test_big_loss_halts_new_trades_until_a_person_clears_it(folder):
    write(folder, NOW, signals=[])
    run(folder, Bybit())
    later = NOW + timedelta(days=1)
    write(folder, later)
    bybit = Bybit(equity='7900')
    said, _ = run(folder, bybit, later)
    assert 'HALTED' in said and not bybit.orders
    write(folder, later + timedelta(days=1))
    bybit.equity = '9900'
    assert 'HALTED' in run(folder, bybit, later + timedelta(days=1))[0] and not bybit.orders


def test_closes_on_the_tenth_day_and_records_the_result(folder):
    bybit = Bybit()
    run(folder, bybit)
    write(folder, NOW, signals=[])
    run(folder, bybit, NOW + timedelta(days=9))
    assert len(bybit.orders) == 1
    run(folder, bybit, NOW + timedelta(days=10))
    end = bybit.orders['aq-261224-AAAUSDT-end']
    assert end['reduceOnly'] and end['side'] == 'Sell' and not bybit.positions
    bybit.pnl = [dict(closedPnl='12.5')]
    _, state = run(folder, bybit, NOW + timedelta(days=10, hours=1))
    assert state['trades']['aq-261224-AAAUSDT']['status'] == 'closed'
    page = render(folder / 'x', [], [], [], NOW, demo=folder / 'demo.json', exam=folder)
    assert 'закрыта' in page and '1 из 1' in page


def test_yesterdays_ticket_is_not_opened_late(folder):
    bybit = Bybit()
    run(folder, bybit, NOW + timedelta(days=1))
    assert not bybit.orders


def test_key_file_must_be_private(tmp_path):
    path = tmp_path / 'k.json'
    assert demo.connect(path) is None
    path.write_text('{"key": "k", "secret": "s"}')
    path.chmod(0o644)
    with pytest.raises(ValueError):
        demo.connect(path)
    path.chmod(0o600)
    assert demo.connect(path)


def test_only_play_money_places_exist(folder):
    assert {host for pair in demo.PLACES.values() for host in pair[:1]} == {'https://api-demo.bybit.com', 'https://api-testnet.bybit.com'}
    with pytest.raises(KeyError):
        demo.Client('k', 's', Bybit(), place='mainnet')


def test_testnet_uses_its_own_host_and_record(folder):
    run(folder, Bybit())
    bybit = Bybit()
    demo.run(folder, demo.Client('k', 's', bybit, 3, 'testnet'), NOW, LIMITS)
    assert bybit.hosts == {'api-testnet.bybit.com'} and len(bybit.orders) == 1
    assert json.loads((folder / 'demo.json').read_text())['place'] == 'testnet'
    assert len(list(folder.glob('demo-demo-*.json'))) == 1


def test_testnet_keeps_the_shape_of_the_trade(folder):
    bybit = Bybit(price=200.0)
    demo.run(folder, demo.Client('k', 's', bybit, 3, 'testnet'), NOW, LIMITS)
    order, = bybit.orders.values()
    assert (order['stopLoss'], order['takeProfit'], order['qty']) == ('180', '230', '2.5')


def test_unfilled_order_is_not_called_open_forever(folder):
    bybit = Bybit()
    run(folder, bybit)
    bybit.positions.clear()
    assert run(folder, bybit)[1]['trades']['aq-261224-AAAUSDT']['status'] == 'open'
    assert run(folder, bybit, NOW + timedelta(days=1))[1]['trades']['aq-261224-AAAUSDT']['status'] == 'skipped'


def test_trial_opens_checks_and_closes():
    bybit, said = Bybit(), []
    assert demo.trial(demo.Client('k', 's', bybit), said.append, wait=lambda s: None)
    assert not bybit.positions and [o['side'] for o in bybit.orders.values()] == ['Buy', 'Sell'] and 'Всё работает' in said[-1]
    bybit.positions['BTCUSDT'] = dict(symbol='BTCUSDT', side='Buy', size='1')
    assert not demo.trial(demo.Client('k', 's', bybit), said.append) and len(bybit.orders) == 2


def test_trial_leaves_nothing_open_when_the_stop_is_missing():
    bybit, said = Bybit(), []

    def careless(url, headers, body):
        answer = bybit(url, headers, body)
        for p in bybit.positions.values():
            p['stopLoss'] = ''
        return answer
    assert not demo.trial(demo.Client('k', 's', careless), said.append, wait=lambda s: None)
    assert not bybit.positions and 'НЕ СТОИТ' in said[0]


def test_a_key_without_rights_does_not_use_up_the_ticket(folder):
    bybit = Bybit()

    def read_only(url, headers, body):
        return bybit(url, headers, body) if body is None else dict(retCode=10005, retMsg='Permission denied')
    with pytest.raises(demo.Refused):
        run(folder, read_only)
    assert run(folder, bybit)[1]['trades']['aq-261224-AAAUSDT']['status'] == 'open'


@pytest.mark.parametrize('read_only, saved', [(1, False), (0, True)])
def test_key_is_saved_only_when_it_can_trade(tmp_path, monkeypatch, read_only, saved):
    def exchange(url, headers, body):
        if 'time' in url:
            return dict(retCode=0, time=int(time.time() * 1000))
        return dict(retCode=0, result=dict(readOnly=read_only, permissions=dict(ContractTrade=['Order', 'Position']), list=[dict(totalEquity='5')]))
    client = demo.Client
    monkeypatch.setattr(demo, 'KEY', tmp_path / 'a/key.json')
    monkeypatch.setattr(demo, 'Client', lambda k, s, **kw: client(k, s, exchange, **kw))
    monkeypatch.setattr('builtins.input', lambda text: 'k')
    monkeypatch.setattr(demo.getpass, 'getpass', lambda text: 's')
    from auraquant.cli import main
    assert main(['demo', '--key']) == (0 if saved else 1) and demo.KEY.exists() is saved
