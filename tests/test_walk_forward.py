from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from auraquant.backtest import run_walk_forward
from auraquant.domain import Candle, RunConfig
from auraquant.report import walk_forward_report_to_dict


def candles_from_closes(closes: list[str]) -> list[Candle]:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return [
        Candle(
            open_time=start + timedelta(hours=4 * index),
            open=Decimal(close),
            high=Decimal(close) + Decimal("1"),
            low=Decimal(close) - Decimal("1"),
            close=Decimal(close),
            volume=Decimal("10"),
        )
        for index, close in enumerate(closes)
    ]


def config() -> RunConfig:
    return RunConfig(
        initial_cash=Decimal("1000"),
        fee_rate=Decimal("0"),
        slippage_rate=Decimal("0"),
        fast_window=2,
        slow_window=3,
        allocation_fraction=Decimal("1"),
    )


def test_walk_forward_uses_only_sequential_test_windows_and_allows_boundary_signal() -> None:
    candles = candles_from_closes(["10", "10", "10", "9", "12", "13", "14"])

    report = run_walk_forward(candles, config(), folds=2)

    assert report.evaluated_candles == 4
    assert report.config == config()
    assert [fold.test_candle_count for fold in report.folds] == [2, 2]
    assert [fold.warmup_candle_count for fold in report.folds] == [3, 5]
    assert report.folds[0].test_start == candles[3].open_time
    assert report.folds[0].test_end == candles[4].open_time
    assert report.folds[0].backtest.trades == ()
    assert [(trade.side, trade.fill_time) for trade in report.folds[1].backtest.trades] == [
        ("buy", candles[5].open_time)
    ]
    assert len(report.folds[0].backtest.equity_curve) == 2
    assert len(report.folds[1].backtest.equity_curve) == 2


def test_walk_forward_resets_each_fold_and_excludes_historical_fills() -> None:
    candles = candles_from_closes(["10", "10", "10", "11", "12", "11", "9", "8"])

    report = run_walk_forward(candles, config(), folds=2)

    assert [trade.side for trade in report.folds[0].backtest.trades] == ["buy"]
    assert report.folds[0].backtest.trades[0].fill_time == candles[4].open_time
    # The previous fold's buy is not carried into this fold; its historical sell has no position to close.
    assert report.folds[1].backtest.trades == ()
    assert report.folds[1].backtest.final_equity == config().initial_cash


def test_walk_forward_summary_and_json_include_strategy_and_benchmark_results() -> None:
    candles = candles_from_closes(["10", "10", "10", "9", "12", "13", "14"])

    report = run_walk_forward(candles, config(), folds=2)
    payload = walk_forward_report_to_dict(report)

    assert report.fold_count == 2
    assert report.completed_trades == 0
    assert report.positive_folds == 1
    assert report.benchmark_beating_folds == sum(
        fold.backtest.net_return > fold.backtest.benchmark.net_return for fold in report.folds
    )
    assert report.worst_fold_net_return == min(fold.backtest.net_return for fold in report.folds)
    assert payload["mode"] == "walk_forward"
    assert payload["summary"]["fold_count"] == 2
    assert payload["folds"][1]["benchmark"]["name"] == "buy_and_hold"
    assert payload["folds"][1]["metrics"]["fill_count"] == 1


@pytest.mark.parametrize("folds", [0, 1])
def test_walk_forward_requires_at_least_two_folds(folds: int) -> None:
    with pytest.raises(ValueError, match="at least two folds"):
        run_walk_forward(candles_from_closes(["10"] * 10), config(), folds=folds)


def test_walk_forward_requires_two_test_candles_per_fold_after_warmup() -> None:
    with pytest.raises(ValueError, match="at least 7 candles"):
        run_walk_forward(candles_from_closes(["10"] * 6), config(), folds=2)
