from datetime import datetime, timedelta, timezone
from decimal import Decimal

from auraquant.backtest import run_backtest
from auraquant.domain import Candle, RunConfig


def candles_for_crossing() -> list[Candle]:
    closes = ["10", "10", "10", "11", "12", "11", "9", "8"]
    opens = ["10", "10", "10", "11", "120", "11", "9", "80"]
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return [
        Candle(
            open_time=start + timedelta(hours=4 * index),
            open=Decimal(opens[index]),
            high=max(Decimal(opens[index]), Decimal(close)) + Decimal("1"),
            low=min(Decimal(opens[index]), Decimal(close)) - Decimal("1"),
            close=Decimal(close),
            volume=Decimal("10"),
        )
        for index, close in enumerate(closes)
    ]


def config(fee: str = "0", slippage: str = "0") -> RunConfig:
    return RunConfig(
        initial_cash=Decimal("1000"),
        fee_rate=Decimal(fee),
        slippage_rate=Decimal(slippage),
        fast_window=2,
        slow_window=3,
        allocation_fraction=Decimal("1"),
    )


def test_signal_fills_at_next_candle_open() -> None:
    candles = candles_for_crossing()
    report = run_backtest(candles, config(), symbol="BTCUSDT", interval="4h")

    assert [(trade.side, trade.signal_time, trade.fill_time) for trade in report.trades] == [
        ("buy", candles[3].open_time, candles[4].open_time),
        ("sell", candles[6].open_time, candles[7].open_time),
    ]
    assert report.trades[0].price == Decimal("120")
    assert report.trades[1].price == Decimal("80")


def test_fees_and_slippage_reduce_equity() -> None:
    candles = candles_for_crossing()
    zero_cost = run_backtest(candles, config())
    with_costs = run_backtest(candles, config(fee="0.01", slippage="0.01"))

    assert with_costs.final_equity < zero_cost.final_equity
    assert with_costs.total_fees > Decimal("0")


def test_report_contains_drawdown_and_completed_trade_count() -> None:
    report = run_backtest(candles_for_crossing(), config())

    assert report.completed_trades == 1
    assert report.max_drawdown > Decimal("0")
    assert report.final_equity == report.equity_curve[-1]
    assert report.benchmark.final_equity == Decimal("800")
    assert report.benchmark.net_return == Decimal("-0.2")


def test_buy_and_hold_benchmark_includes_entry_costs() -> None:
    report = run_backtest(candles_for_crossing(), config(fee="0.01", slippage="0.01"))

    assert report.benchmark.total_fees > Decimal("0")
    assert report.benchmark.final_equity < Decimal("800")


def test_buy_and_hold_drawdown_includes_first_candle_loss() -> None:
    candles = candles_for_crossing()
    first = candles[0]
    candles[0] = Candle(
        open_time=first.open_time,
        open=Decimal("10"),
        high=Decimal("10"),
        low=Decimal("5"),
        close=Decimal("5"),
        volume=first.volume,
    )

    report = run_backtest(candles, config())

    assert report.benchmark.max_drawdown == Decimal("0.5")


def test_short_window_is_reported_without_trades() -> None:
    report = run_backtest(candles_for_crossing()[:2], config())

    assert report.status == "NO_TRADE"
    assert report.trades == ()
