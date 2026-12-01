"""Event-driven, long-only spot backtest accounting."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Sequence

from .data import validate_candles
from .domain import Candle, RunConfig, Trade
from .strategy import generate_signals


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


def _max_drawdown(equity_curve: Sequence[Decimal]) -> Decimal:
    peak = Decimal("0")
    maximum = Decimal("0")
    for equity in equity_curve:
        peak = max(peak, equity)
        if peak:
            maximum = max(maximum, (peak - equity) / peak)
    return maximum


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

    signals = generate_signals(ordered_candles, config.fast_window, config.slow_window)
    scheduled = {signal.candle_index + 1: signal for signal in signals if signal.candle_index + 1 < len(ordered_candles)}
    cash = config.initial_cash
    quantity = Decimal("0")
    trades: list[Trade] = []
    equity_curve: list[Decimal] = []

    for index, candle in enumerate(ordered_candles):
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
    )
