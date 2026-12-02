# AuraQuant

AuraQuant is an offline-first research CLI for testing deterministic BTC/USDT spot strategies. The first executable slice loads 4-hour candles, runs a long-only SMA crossover backtest, applies configurable fees and adverse slippage, and emits a reproducible JSON report.

## Safety boundary

This MVP is research and simulation only. It does not accept API keys, access private account endpoints, submit orders, withdraw funds, use leverage, short, or trade live. The `paper` command labels simulated fills; it is not a claim about real execution quality or profitability.

## Setup

Python 3.11+ is required. The runtime uses only the standard library. Install the package and pytest in a virtual environment:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e . pytest
```

## Offline backtest

The repository includes a tiny fixture for a no-network smoke test:

```bash
python -m auraquant backtest --csv tests/fixtures/btcusdt-4h.csv
```

The result is JSON with the active strategy and cost configuration, status, equity curve, metrics, and simulated fills. Decimal values are serialized as strings for stable output.

## Public Binance candles

When `--csv` is omitted, the CLI reads public market candles from Binance's klines endpoint. No API key is needed for this public data path:

```bash
python -m auraquant backtest --symbol BTCUSDT --interval 4h --limit 500
python -m auraquant paper --symbol BTCUSDT --interval 4h --limit 200
```

Public candle loaders omit the currently forming candle, so a backtest or simulated paper run never treats an interim close as final. The latest-window loader asks for one extra row when possible before filtering; Binance's 1,000-row endpoint cap means a request for the maximum may return one fewer completed candle if the current candle is present.

Use `--candles-output replay.csv` with `backtest` or `walk-forward` to save the exact closed candle set used by the run. The file can be supplied later with `--csv` for a reproducible offline replay without another Binance request.

For historical backtests, pass a timezone-aware ISO-8601 range. The start is inclusive and the end is exclusive; Binance pages are fetched automatically. The JSON report includes a buy-and-hold benchmark over the same candles, with the configured entry fee and slippage:

```bash
python -m auraquant backtest --symbol BTCUSDT --interval 4h \
  --start-time 2021-01-01T00:00:00Z --end-time 2025-01-01T00:00:00Z
```

The benchmark buys at the first candle's open and marks the position at each close. It includes entry fees and adverse slippage and remains marked to market at the end of the range, without an assumed liquidation.

## Walk-forward evaluation

Run `walk-forward` to measure the fixed strategy on sequential out-of-sample windows. The first `slow_window` candles warm up the SMA; the rest are split into at least two test folds. Each fold starts with fresh cash and no position, while earlier candles supply indicator history only. Parameters are held fixed across folds; this command does not optimize them. Every fold reports strategy metrics beside buy-and-hold for the same test candles:

```bash
python -m auraquant walk-forward --symbol BTCUSDT --interval 4h \
  --start-time 2021-01-01T00:00:00Z --end-time 2025-01-01T00:00:00Z --folds 5
```

CSV fixtures are supported too, as long as they contain at least `slow_window + 2 * folds` candles. Fold summaries include mean, median, and worst strategy return, plus counts of positive folds and folds beating buy-and-hold. These metrics describe historical simulation and do not establish future profitability.

Each fold's `test_start` and `test_end` are the inclusive open times of its first and last evaluated candles. Open positions are marked to market at the fold's last close, with no assumed liquidation.

Use `--output report.json` to write the report to a file. Strategy and cost parameters can be overridden with `--fast-window`, `--slow-window`, `--fee-rate`, `--slippage-rate`, `--initial-cash`, and `--allocation-fraction`.

The default demonstration settings are a 20/50 SMA crossover, 0.10% fee, 0.05% adverse slippage, 95% cash allocation, and a 10,000 USDT starting balance. These are simulation defaults, not an approved risk policy.

## Tests

```bash
python3 -m pytest -q
```

The test suite uses local fixtures and does not require network access.
