from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D

from auraquant.domain import Candle
from auraquant.riskindex import LAGS
from auraquant.dashboard import render
from auraquant.signals import collect, update

NOW = datetime(2026, 1, 10, 9, tzinfo=timezone.utc)


def world():
    days = [date(2024, 6, 1) + timedelta(days=i) for i in range(700)]
    calm = {n: {d: 700.0 - i for i, d in enumerate(days)} for n in LAGS}  # always below its past

    def load(symbol, interval, start, end):
        count, sign = int((end - start) / timedelta(hours=4)), 1 if symbol == 'BTCUSDT' else -1
        out = []
        for i in range(count):
            p = D(1000 + sign * i)
            out.append(Candle(start + timedelta(hours=4 * i), p, p, p, p, D(1)))
        return out

    return calm, load


def test_rows_follow_both_analyses():
    calm, load = world()
    result = collect(calm, 3, NOW, load)
    assert [r['day'] for r in result['BTCUSDT']] == ['2026-01-08', '2026-01-09', '2026-01-10']
    btc, eth = result['BTCUSDT'][-1], result['ETHUSDT'][-1]
    assert (btc['trend'], btc['geo'], btc['composite']) == (1, 1, 1)
    assert (eth['trend'], eth['geo'], eth['composite']) == (-1, 0, 0)  # falling price, calm world: stay out


def test_update_runs_once_a_day_and_announces_changes(tmp_path):
    calm, load = world()
    sent = []
    assert update(tmp_path, sent.append, NOW, lambda: calm, load)
    assert not update(tmp_path, sent.append, NOW + timedelta(hours=1), lambda: calm, load)
    assert update(tmp_path, sent.append, NOW + timedelta(days=1), lambda: calm, load)
    assert len(sent) == 1 and 'BTCUSDT: ЛОНГ' in sent[0] and 'НЕ доказано' in sent[0]
    page = render(tmp_path / 'none', [], [], [], NOW, tmp_path / 'signals.json')
    assert '<dd>Лонг</dd>' in page and 'не доказана' in page
