"""Command-line entry point for offline backtest and simulated Paper runs."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from decimal import Decimal, DecimalException, InvalidOperation
from pathlib import Path
from typing import Sequence

from .backtest import run_backtest, run_walk_forward
from .data import load_binance_klines, load_binance_klines_range, load_csv, validate_candle_interval, write_csv
from .domain import RunConfig
from .report import report_to_dict, walk_forward_report_to_dict


def _decimal_arg(value: str) -> Decimal:
    try:
        return Decimal(value)
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError(f"invalid decimal: {value}") from exc


def _datetime_arg(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("timestamp must include a timezone, for example Z")
    return parsed.astimezone(timezone.utc)


def _validate_output_paths(report_path: Path | None, candles_path: Path | None) -> None:
    if report_path is None or candles_path is None:
        return
    if report_path.resolve() == candles_path.resolve():
        raise ValueError("--output and --candles-output must be different paths")
    if report_path.exists() and candles_path.exists() and os.path.samefile(report_path, candles_path):
        raise ValueError("--output and --candles-output must be different paths")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="auraquant", description="Offline BTC/USDT backtest and simulated Paper runner")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("backtest", "paper", "walk-forward"):
        command = commands.add_parser(name, help=f"run a {name} using historical/public candles")
        if name in {"backtest", "walk-forward"}:
            command.add_argument("--data", type=Path, help="strict offline research CSV")
            command.add_argument("--config", type=Path, help="strict research JSON configuration")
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
        if name in {"backtest", "walk-forward"}:
            command.add_argument("--start-time", type=_datetime_arg, help="inclusive UTC ISO-8601 start time")
            command.add_argument("--end-time", type=_datetime_arg, help="exclusive UTC ISO-8601 end time")
            command.add_argument("--candles-output", type=Path, help="save the exact input candles as replayable CSV")
        if name == "walk-forward":
            command.add_argument("--folds", type=int, default=5, help="number of chronological test windows")
    from . import registry

    registry.add_parser(commands, _datetime_arg)
    from . import forward

    forward.add_parser(commands)
    from . import feeds

    feeds.add_parser(commands)
    from . import watch

    watch.add_parser(commands)
    from . import signals

    signals.add_parser(commands)
    from . import demo

    demo.add_parser(commands)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    arguments = list(sys.argv[1:] if argv is None else argv)
    args = parser.parse_args(arguments)
    try:
        if args.command == "research":
            from . import registry

            return registry.main(args)
        if args.command == "signals":
            from . import signals

            return signals.main(args)
        if args.command == "demo":
            from . import demo

            return demo.main(args)
        if args.command == "watch":
            from . import watch

            return watch.main(args)
        if args.command == "feeds":
            from . import feeds

            return feeds.main(args)
        if args.command == "forward":
            from . import forward

            return forward.main(args)
        if getattr(args, "data", None) is not None or getattr(args, "config", None) is not None:
            from . import research

            allowed = {"--data", "--config", "--output"}
            if args.command == "walk-forward":
                allowed.add("--folds")
            if any(token.startswith("--") and token.split("=", 1)[0] not in allowed for token in arguments):
                names = ", ".join(sorted(allowed))
                raise ValueError(f"strict research mode accepts only {names}; set strategy and costs in config")
            if args.data is None or args.config is None:
                raise ValueError("--data and --config must be supplied together")
            if args.csv is not None or args.start_time is not None or args.end_time is not None or args.candles_output is not None:
                raise ValueError("strict research mode cannot be combined with legacy data options")
            if args.output is not None and args.output.resolve() in {args.data.resolve(), args.config.resolve()}:
                raise ValueError("output must not overwrite data or config")
            config = research.load_config(args.config)
            candles, digest = research.load_candles(args.data, config.timeframe_seconds)
            if args.command == "walk-forward":
                from .research_evaluation import run_walk_forward as run_strict_walk_forward

                payload = run_strict_walk_forward(candles, config, digest, folds=args.folds)
            else:
                payload = research.run_backtest(candles, config, digest)
            if args.output is None:
                sys.stdout.write(research.serialize_report(payload))
            else:
                research.write_report(args.output, payload)
            return 0
        _validate_output_paths(args.output, getattr(args, "candles_output", None))
        start_time = getattr(args, "start_time", None)
        end_time = getattr(args, "end_time", None)
        if (start_time is None) != (end_time is None):
            raise ValueError("both --start-time and --end-time are required for a date range")
        if args.csv is not None:
            if start_time is not None:
                raise ValueError("--start-time and --end-time require public Binance data, not --csv")
            candles = validate_candle_interval(load_csv(args.csv), args.interval)
            source = f"csv:{args.csv}"
        elif start_time is not None:
            candles = load_binance_klines_range(args.symbol, args.interval, start_time, end_time)
            source = "binance:public-klines-range"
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
        report_args = {
            "symbol": args.symbol,
            "interval": args.interval,
            "source": source,
        }
        if args.command == "walk-forward":
            report = run_walk_forward(candles, config, folds=args.folds, **report_args)
            payload = walk_forward_report_to_dict(report)
        else:
            report = run_backtest(candles, config, mode=args.command, **report_args)
            payload = report_to_dict(report)
        if getattr(args, "candles_output", None) is not None:
            write_csv(args.candles_output, candles)
        rendered = json.dumps(payload, indent=2, sort_keys=True) + "\n"
        if args.output is None:
            sys.stdout.write(rendered)
        else:
            args.output.write_text(rendered, encoding="utf-8")
        return 0
    except (OSError, ValueError, DecimalException, TimeoutError, json.JSONDecodeError) as exc:
        parser.print_usage(sys.stderr)
        sys.stderr.write(f"{parser.prog}: error: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
