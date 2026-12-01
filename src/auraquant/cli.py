"""Command-line entry point for offline backtest and simulated Paper runs."""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Sequence

from .backtest import run_backtest
from .data import load_binance_klines, load_csv, validate_candle_interval
from .domain import RunConfig
from .report import report_to_dict


def _decimal_arg(value: str) -> Decimal:
    try:
        return Decimal(value)
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError(f"invalid decimal: {value}") from exc


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="auraquant", description="Offline BTC/USDT backtest and simulated Paper runner")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("backtest", "paper"):
        command = commands.add_parser(name, help=f"run a {name} using historical/public candles")
        command.add_argument("--csv", type=Path, help="local CSV candle file")
        command.add_argument("--symbol", default="BTCUSDT")
        command.add_argument("--interval", default="4h")
        command.add_argument("--limit", type=int, default=500)
        command.add_argument("--initial-cash", type=_decimal_arg, default=Decimal("10000"))
        command.add_argument("--fee-rate", type=_decimal_arg, default=Decimal("0.001"))
        command.add_argument("--slippage-rate", type=_decimal_arg, default=Decimal("0.0005"))
        command.add_argument("--fast-window", type=int, default=20)
        command.add_argument("--slow-window", type=int, default=50)
        command.add_argument("--allocation-fraction", type=_decimal_arg, default=Decimal("0.95"))
        command.add_argument("--output", type=Path, help="write JSON to this file instead of stdout")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.csv is not None:
            candles = validate_candle_interval(load_csv(args.csv), args.interval)
            source = f"csv:{args.csv}"
        else:
            candles = load_binance_klines(args.symbol, args.interval, args.limit)
            source = "binance:public-klines"
        config = RunConfig(
            initial_cash=args.initial_cash,
            fee_rate=args.fee_rate,
            slippage_rate=args.slippage_rate,
            fast_window=args.fast_window,
            slow_window=args.slow_window,
            allocation_fraction=args.allocation_fraction,
        )
        report = run_backtest(
            candles,
            config,
            mode=args.command,
            symbol=args.symbol,
            interval=args.interval,
            source=source,
        )
        rendered = json.dumps(report_to_dict(report), indent=2, sort_keys=True) + "\n"
        if args.output is None:
            sys.stdout.write(rendered)
        else:
            args.output.write_text(rendered, encoding="utf-8")
        return 0
    except (OSError, ValueError, TimeoutError, json.JSONDecodeError) as exc:
        parser.print_usage(sys.stderr)
        sys.stderr.write(f"{parser.prog}: error: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
