import pytest

from auraquant.paper import COST, START, account


def rows(prices, directions, size=0.5, symbols=('A', 'B')):
    return [dict(day=f'2027-01-{n + 1:02}', symbol=s, price=str(p), composite=d, size=size)
            for n, (p, d) in enumerate(zip(prices, directions)) for s in symbols]


def test_a_signal_is_traded_at_the_next_price():
    curve = account(rows([100, 80, 80], [-1, -1, -1]))['curve']
    assert curve[-1][1] == pytest.approx(START * (1 - 0.5 * COST))  # the first fall is missed on purpose
    assert curve[-1][2] == pytest.approx(START * 0.8)


def test_short_gains_when_the_price_falls_and_long_loses():
    short = account(rows([100, 100, 90], [-1, -1, -1]))
    long = account(rows([100, 100, 90], [1, 1, 1]))
    assert short['curve'][-1][1] == pytest.approx(START * 1.05, rel=2e-3)
    assert long['curve'][-1][1] == pytest.approx(START * 0.95, rel=2e-3)
    assert long['drawdown'] == pytest.approx(0.05, rel=0.05) and long['trades'] == 2


def test_out_of_market_changes_nothing():
    assert [v for _, v, _ in account(rows([100, 50, 200], [0, 0, 0]))['curve']] == [START] * 3


def test_repeated_and_partial_days_do_not_rewrite_the_record():
    base = rows([100, 100, 90], [-1, -1, -1])
    later = [dict(r, composite=1, price='1') for r in base] + [dict(base[0], day='2027-01-09')]
    assert account(base + later) == account(base)
    assert account([])['curve'] == []
