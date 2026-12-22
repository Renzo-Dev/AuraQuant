import json
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D
from urllib.parse import urlparse

import pytest

from auraquant.carry import build_bars
from auraquant.data import load_binance_klines_range
from auraquant.domain import Candle
from auraquant.registry import RegistryError
from test_carry import START, STEP, bars, run
from test_futures_data import no_sleep, serve  # noqa: F401
from test_registry import env  # noqa: F401
from test_registry_carry import CARRY, epoch2  # noqa: F401


def marked(data, high=None):
    return [replace(b, mark_open=b.fut_open, mark_high=D(str(high)) if high else b.fut_open) for b in data]


def test_trade_price_wick_does_not_liquidate_when_mark_stays_low():
    highs = [None] * 8 + [250] + [None] * 3
    data = bars(12, rate='0', highs=highs)
    assert run(data)['liquidations'] == 1
    assert run(marked(data))['liquidations'] == 0


def test_mark_high_liquidates_even_when_trades_stay_low():
    data = marked(bars(12, rate='0'))
    data[8] = replace(data[8], mark_high=D(250))
    assert run(data)['liquidations'] == 1


def test_funding_is_settled_on_mark_price():
    data = [replace(b, mark_open=D(200), mark_high=D(100)) for b in bars(12)]
    assert D(run(data)['funding_income']) == D('2.0')


def test_build_bars_joins_mark_and_rejects_misalignment():
    spot = [Candle(START + STEP * i, D(1), D(1), D(1), D(1), D(1)) for i in range(2)]
    mark = [Candle(c.open_time, D(2), D(3), D(1), D(2), D(0)) for c in spot]
    funding = [(START, D(0))]
    built = build_bars(spot, spot, funding, 14400, mark=mark)
    assert (built[0].mark_open, built[0].mark_high) == (D(2), D(3))
    assert build_bars(spot, spot, funding, 14400)[0].mark_high is None
    with pytest.raises(ValueError, match='align'):
        build_bars(spot, spot, funding, 14400, mark=mark[1:])


def test_mark_klines_use_mark_endpoint(monkeypatch):
    t0 = int(START.timestamp() * 1000)
    urls = serve(monkeypatch, [[[t0, '1', '2', '0.5', '1.5', '0']]])
    assert len(load_binance_klines_range('BTCUSDT', '4h', START, START + timedelta(hours=4), market='mark')) == 1
    assert urlparse(urls[0]).path == '/fapi/v1/markPriceKlines'


def test_epoch_with_mark_requires_it_for_carry(epoch2):  # noqa: F811
    reg, f = epoch2['reg'], epoch2['files']
    legs = dict(futures=f['futures_development'], funding=f['funding_development'])
    with pytest.raises(RegistryError, match='--mark'):
        reg.run('H-001', epoch2['carry'], epoch2['dev'], mark=epoch2['dev'], **legs)
    reg.new_epoch(**f, mark_development=epoch2['dev'], mark_holdout=epoch2['hold'])
    with pytest.raises(RegistryError, match='--mark'):
        reg.run('H-001', epoch2['carry'], epoch2['dev'], **legs)
    with pytest.raises(RegistryError, match='mark data does not match'):
        reg.run('H-001', epoch2['carry'], epoch2['dev'], mark=epoch2['hold'], **legs)
    assert reg.run('H-001', epoch2['carry'], epoch2['dev'], mark=epoch2['dev'], **legs)['type'] == 'run'
    reg.freeze('H-001', epoch2['carry'])
    result = reg.holdout('H-001', epoch2['hold'], futures=f['futures_holdout'], funding=f['funding_holdout'],
                         mark=epoch2['hold'])
    assert result['epoch'] == 3


def test_epoch_needs_both_mark_files(epoch2):  # noqa: F811
    with pytest.raises(RegistryError, match='mark'):
        epoch2['reg'].new_epoch(**epoch2['files'], mark_development=epoch2['dev'])
