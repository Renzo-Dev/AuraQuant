"""Event-driven, long-only spot backtest accounting."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Sequence

from .data import validate_candles
from .domain import Candle, RunConfig, Trade
from .strategy import generate_signals


@dataclass(frozen=True, slots=True)
class BenchmarkReport:
    name: str
    final_equity: Decimal
    net_return: Decimal
    max_drawdown: Decimal
    total_fees: Decimal


@dataclass(frozen=True, slots=True)
class BacktestReport:
    mode: str
    symbol: str
    interval: str
    source: str
    config: RunConfig
    status: str
    trades: tuple[Trade, ...]
    equity_curve: tuple[Decimal, ...]
    final_equity: Decimal
    net_return: Decimal
    max_drawdown: Decimal
    total_fees: Decimal
    completed_trades: int
    benchmark: BenchmarkReport


@dataclass(frozen=True, slots=True)
class WalkForwardFold:
    index: int
    warmup_candle_count: int
    test_candle_count: int
    test_start: datetime
    test_end: datetime
    backtest: BacktestReport


@dataclass(frozen=True, slots=True)
class WalkForwardReport:
    symbol: str
    interval: str
    source: str
    config: RunConfig
    folds: tuple[WalkForwardFold, ...]
    evaluated_candles: int
    mean_net_return: Decimal
    median_net_return: Decimal
    worst_fold_net_return: Decimal
    positive_folds: int
    benchmark_beating_folds: int
    completed_trades: int

    @property
    def fold_count(self) -> int:
        return len(self.folds)


def _max_drawdown(equity_curve: Sequence[Decimal]) -> Decimal:
    peak = Decimal("0")
    maximum = Decimal("0")
    for equity in equity_curve:
        peak = max(peak, equity)
        if peak:
            maximum = max(maximum, (peak - equity) / peak)
    return maximum


def _buy_and_hold_benchmark(candles: Sequence[Candle], config: RunConfig) -> BenchmarkReport:
    first_candle = candles[0]
    execution_price = first_candle.open * (Decimal("1") + config.slippage_rate)
    budget = config.initial_cash * config.allocation_fraction
    quantity = budget / (execution_price * (Decimal("1") + config.fee_rate))
    notional = quantity * execution_price
    fee = notional * config.fee_rate
    cash = config.initial_cash - notional - fee
    equity_curve = [config.initial_cash]
    equity_curve.extend(cash + quantity * candle.close for candle in candles)
    final_equity = equity_curve[-1]
    return BenchmarkReport(
        name="buy_and_hold",
        final_equity=final_equity,
        net_return=(final_equity / config.initial_cash) - Decimal("1"),
        max_drawdown=_max_drawdown(equity_curve),
        total_fees=fee,
    )


def run_backtest(
    candles: Sequence[Candle],
    config: RunConfig,
    mode: str = "backtest",
    *,
    symbol: str = "BTCUSDT",
    interval: str = "4h",
    source: str = "fixture",
) -> BacktestReport:
    ordered_candles = validate_candles(candles)
    if not ordered_candles:
        raise ValueError("at least one candle is required")

    return _run_backtest_window(
        ordered_candles,
        config,
        mode,
        symbol=symbol,
        interval=interval,
        source=source,
        evaluation_start=0,
        evaluation_end=len(ordered_candles),
    )


def _run_backtest_window(
    ordered_candles: Sequence[Candle],
    config: RunConfig,
    mode: str,
    *,
    symbol: str,
    interval: str,
    source: str,
    evaluation_start: int,
    evaluation_end: int,
) -> BacktestReport:
    evaluation_candles = ordered_candles[evaluation_start:evaluation_end]
    if not evaluation_candles:
        raise ValueError("at least one evaluation candle is required")

    signals = generate_signals(ordered_candles[:evaluation_end], config.fast_window, config.slow_window)
    scheduled = {
        signal.candle_index + 1: signal
        for signal in signals
        if evaluation_start <= signal.candle_index + 1 < evaluation_end
    }
    cash = config.initial_cash
    quantity = Decimal("0")
    trades: list[Trade] = []
    equity_curve: list[Decimal] = []

    for index in range(evaluation_start, evaluation_end):
        candle = ordered_candles[index]
        signal = scheduled.get(index)
        if signal is not None and signal.side == "buy" and quantity == 0:
            execution_price = candle.open * (Decimal("1") + config.slippage_rate)
            budget = cash * config.allocation_fraction
            trade_quantity = budget / (execution_price * (Decimal("1") + config.fee_rate))
            notional = trade_quantity * execution_price
            fee = notional * config.fee_rate
            cash -= notional + fee
            quantity = trade_quantity
            trades.append(
                Trade("buy", signal.signal_time, candle.open_time, execution_price, trade_quantity, fee)
            )
        elif signal is not None and signal.side == "sell" and quantity > 0:
            execution_price = candle.open * (Decimal("1") - config.slippage_rate)
            notional = quantity * execution_price
            fee = notional * config.fee_rate
            cash += notional - fee
            trades.append(Trade("sell", signal.signal_time, candle.open_time, execution_price, quantity, fee))
            quantity = Decimal("0")
        equity_curve.append(cash + quantity * candle.close)

    final_equity = equity_curve[-1]
    return BacktestReport(
        mode=mode,
        symbol=symbol,
        interval=interval,
        source=source,
        config=config,
        status="OK" if trades else "NO_TRADE",
        trades=tuple(trades),
        equity_curve=tuple(equity_curve),
        final_equity=final_equity,
        net_return=(final_equity / config.initial_cash) - Decimal("1"),
        max_drawdown=_max_drawdown(equity_curve),
        total_fees=sum((trade.fee for trade in trades), Decimal("0")),
        completed_trades=sum(1 for trade in trades if trade.side == "sell"),
        benchmark=_buy_and_hold_benchmark(evaluation_candles, config),
    )


def run_walk_forward(
    candles: Sequence[Candle],
    config: RunConfig,
    folds: int = 5,
    *,
    symbol: str = "BTCUSDT",
    interval: str = "4h",
    source: str = "fixture",
) -> WalkForwardReport:
    ordered_candles = validate_candles(candles)
    if not isinstance(folds, int) or isinstance(folds, bool) or folds < 2:
        raise ValueError("walk-forward evaluation requires at least two folds")

    warmup_count = config.slow_window
    minimum_candles = warmup_count + folds * 2
    if len(ordered_candles) < minimum_candles:
        raise ValueError(
            f"walk-forward evaluation requires at least {minimum_candles} candles "
            f"({warmup_count} warm-up and two per fold)"
        )

    test_candle_count = len(ordered_candles) - warmup_count
    fold_size, remainder = divmod(test_candle_count, folds)
    reports: list[WalkForwardFold] = []
    evaluation_start = warmup_count
    for fold_index in range(folds):
        current_fold_size = fold_size + (1 if fold_index < remainder else 0)
        evaluation_end = evaluation_start + current_fold_size
        backtest = _run_backtest_window(
            ordered_candles,
            config,
            "backtest",
            symbol=symbol,
            interval=interval,
            source=source,
            evaluation_start=evaluation_start,
            evaluation_end=evaluation_end,
        )
        reports.append(
            WalkForwardFold(
                index=fold_index + 1,
                warmup_candle_count=evaluation_start,
                test_candle_count=current_fold_size,
                test_start=ordered_candles[evaluation_start].open_time,
                test_end=ordered_candles[evaluation_end - 1].open_time,
                backtest=backtest,
            )
        )
        evaluation_start = evaluation_end

    returns = sorted(fold.backtest.net_return for fold in reports)
    middle = len(returns) // 2
    median_return = (
        returns[middle]
        if len(returns) % 2
        else (returns[middle - 1] + returns[middle]) / Decimal("2")
    )
    return WalkForwardReport(
        symbol=symbol,
        interval=interval,
        source=source,
        config=config,
        folds=tuple(reports),
        evaluated_candles=sum(fold.test_candle_count for fold in reports),
        mean_net_return=sum(returns, Decimal("0")) / Decimal(len(returns)),
        median_net_return=median_return,
        worst_fold_net_return=min(returns),
        positive_folds=sum(1 for fold in reports if fold.backtest.net_return > 0),
        benchmark_beating_folds=sum(
            1 for fold in reports if fold.backtest.net_return > fold.backtest.benchmark.net_return
        ),
        completed_trades=sum(fold.backtest.completed_trades for fold in reports),
    )
