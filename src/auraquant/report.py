"""Stable JSON serialization for backtest and paper reports."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from .backtest import BacktestReport, WalkForwardReport


def _decimal(value: Decimal) -> str:
    return format(value, "f")


def _time(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def report_to_dict(report: BacktestReport) -> dict[str, Any]:
    return {
        "mode": report.mode,
        "execution": "simulated",
        "symbol": report.symbol,
        "interval": report.interval,
        "source": report.source,
        "status": report.status,
        "config": {
            "initial_cash": _decimal(report.config.initial_cash),
            "fee_rate": _decimal(report.config.fee_rate),
            "slippage_rate": _decimal(report.config.slippage_rate),
            "fast_window": report.config.fast_window,
            "slow_window": report.config.slow_window,
            "allocation_fraction": _decimal(report.config.allocation_fraction),
        },
        "metrics": {
            "final_equity": _decimal(report.final_equity),
            "net_return": _decimal(report.net_return),
            "max_drawdown": _decimal(report.max_drawdown),
            "total_fees": _decimal(report.total_fees),
            "trade_count": report.completed_trades,
            "fill_count": len(report.trades),
        },
        "benchmark": {
            "name": report.benchmark.name,
            "metrics": {
                "final_equity": _decimal(report.benchmark.final_equity),
                "net_return": _decimal(report.benchmark.net_return),
                "max_drawdown": _decimal(report.benchmark.max_drawdown),
                "total_fees": _decimal(report.benchmark.total_fees),
            },
        },
        "equity_curve": [_decimal(value) for value in report.equity_curve],
        "trades": [
            {
                "side": trade.side,
                "signal_time": _time(trade.signal_time),
                "fill_time": _time(trade.fill_time),
                "price": _decimal(trade.price),
                "quantity": _decimal(trade.quantity),
                "fee": _decimal(trade.fee),
            }
            for trade in report.trades
        ],
    }


def walk_forward_report_to_dict(report: WalkForwardReport) -> dict[str, Any]:
    return {
        "mode": "walk_forward",
        "execution": "simulated",
        "symbol": report.symbol,
        "interval": report.interval,
        "source": report.source,
        "config": {
            "initial_cash": _decimal(report.config.initial_cash),
            "fee_rate": _decimal(report.config.fee_rate),
            "slippage_rate": _decimal(report.config.slippage_rate),
            "fast_window": report.config.fast_window,
            "slow_window": report.config.slow_window,
            "allocation_fraction": _decimal(report.config.allocation_fraction),
        },
        "summary": {
            "fold_count": len(report.folds),
            "evaluated_candles": report.evaluated_candles,
            "completed_trades": report.completed_trades,
            "mean_net_return": _decimal(report.mean_net_return),
            "median_net_return": _decimal(report.median_net_return),
            "worst_fold_net_return": _decimal(report.worst_fold_net_return),
            "positive_folds": report.positive_folds,
            "benchmark_beating_folds": report.benchmark_beating_folds,
        },
        "folds": [
            {
                "index": fold.index,
                "warmup_candle_count": fold.warmup_candle_count,
                "evaluation_candle_count": fold.test_candle_count,
                "test_start": _time(fold.test_start),
                "test_end": _time(fold.test_end),
                "metrics": {
                    "final_equity": _decimal(fold.backtest.final_equity),
                    "net_return": _decimal(fold.backtest.net_return),
                    "max_drawdown": _decimal(fold.backtest.max_drawdown),
                    "total_fees": _decimal(fold.backtest.total_fees),
                    "trade_count": fold.backtest.completed_trades,
                    "fill_count": len(fold.backtest.trades),
                },
                "benchmark": {
                    "name": fold.backtest.benchmark.name,
                    "metrics": {
                        "final_equity": _decimal(fold.backtest.benchmark.final_equity),
                        "net_return": _decimal(fold.backtest.benchmark.net_return),
                        "max_drawdown": _decimal(fold.backtest.benchmark.max_drawdown),
                        "total_fees": _decimal(fold.backtest.benchmark.total_fees),
                    },
                },
                "trades": [
                    {
                        "side": trade.side,
                        "signal_time": _time(trade.signal_time),
                        "fill_time": _time(trade.fill_time),
                        "price": _decimal(trade.price),
                        "quantity": _decimal(trade.quantity),
                        "fee": _decimal(trade.fee),
                    }
                    for trade in fold.backtest.trades
                ],
            }
            for fold in report.folds
        ],
    }
