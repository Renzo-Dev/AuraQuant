import io
import zipfile
from datetime import date, timedelta

import pytest

from auraquant import bounce
from auraquant.tickets import Bar, Signal, replay

FIRST, DAY = date(2022, 3, 1), timedelta(days=1)
CALM = Bar(100, 101, 99, 100, 1e6)


def test_trades_against_a_sharp_day_using_only_the_past():
    days = {FIRST + n * DAY: CALM for n in range(20)}
    crash = FIRST + 18 * DAY
    assert bounce.look('X', days, crash)[1] is False
    days[crash] = Bar(100, 100, 95, 96, 1e6)
    assert bounce.look('X', days, crash)[1] is False
    signal, sharp = bounce.look('X', days, crash + DAY)
    assert sharp and signal.side == 1 and signal.atr == pytest.approx((13 * 2 + 5) / 14)
    days[crash] = Bar(100, 105, 100, 104, 1e6)
    assert bounce.look('X', days, crash + DAY)[0].side == -1
    days[crash] = Bar(100, 104, 100, 103.9, 1e6)
    assert bounce.look('X', days, crash + DAY)[1] is False


def test_own_exits_are_used():
    panel = {'X': {FIRST + n * DAY: CALM for n in range(6)}}
    plan = [(FIRST + n * DAY, [Signal('X', 1, 5.0)] if n == 0 else [], []) for n in range(6)]
    _, (trade,) = replay(panel, plan, exits=bounce.EXITS)
    assert (trade.stop, trade.target, trade.closed) == (90, 110, FIRST + 2 * DAY)


def test_cascade_needs_vanishing_open_interest(tmp_path):
    def write(symbol, values):
        text = 'create_time,symbol,sum_open_interest\n' + ''.join(f'2022-03-01 0{n}:00:00,{symbol},{v}\n' for n, v in enumerate(values))
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w') as archive:
            archive.writestr('m.csv', text)
        bounce.metrics(tmp_path, symbol, FIRST).write_bytes(stream.getvalue())
    write('A', [100, 80, 90]), write('B', [100, 80, 91])
    signals = [Signal(s, 1, 1.0) for s in 'ABC']
    (_, kept, seen), = bounce.cascades([(FIRST + DAY, signals, signals)], tmp_path)
    assert [s.symbol for s in kept] == ['A'] and seen == signals
