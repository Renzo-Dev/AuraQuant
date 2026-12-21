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

Transient network failures (timeouts, connection errors, HTTP 429 and 5xx) are retried up to four attempts in total, alternating between `api.binance.com` and Binance's public market-data mirror `data-api.binance.vision`, with 0.5, 1 and 2 second pauses. Each attempt repeats the same query, so pagination never skips or duplicates a page. Client errors such as an unknown symbol and malformed payloads fail at once. A slow network can still make a long range take minutes, because each failed attempt waits for the full timeout.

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

## Strict offline research mode

A separate, opt-in contract adds fee-aware stop-risk sizing and fixed stop-losses without changing the existing `--csv`, `paper`, or `walk-forward` reports:

```bash
python -m auraquant backtest --data examples/synthetic_candles.csv \
  --config examples/research_config.json --output research-report.json
```

The example candles are synthetic, not market evidence. The configuration values are teaching examples, not approved live risk limits. This mode never fetches data. Supply both `--data` and `--config`; only `--output` may accompany them. Strategy and costs come exclusively from the configuration. Omit `--output` to print JSON. Existing output files are never overwritten; choose a new filename for each saved report. Atomic no-clobber publication requires a filesystem supporting hard links.

The strict CSV header is `timestamp,open,high,low,close,volume`. Timestamps identify completed candle opens, must include a timezone, and are normalized to UTC. Rows must be consecutive at `timeframe_seconds`; gaps, duplicates, invalid OHLC, nonfinite numbers, and empty datasets are rejected. The caller is responsible for supplying completed candles for the declared instrument and for verifying data provenance and licensing.

Configuration keys are demonstrated in `examples/research_config.json`. Windows and timeframe are positive integers with `fast_window < slow_window`. Financial values must be JSON strings. Capital and quantity step must be positive; risk, position and stop fractions must lie strictly between zero and one. Fee and slippage are basis points in `[0, 10000)`. Unknown and duplicate keys are rejected.

SMA crossings on completed closes execute at the next open. The first full SMA pair only initializes the strategy. A fixed stop is based on the slipped entry price; an existing stop crossed at the next open fills from that open before any pending signal. Otherwise an intrabar stop uses the stop reference price, including on the entry candle. Adverse slippage and fees apply on both sides. Stop gap losses can exceed the sizing budget. Quantity is rounded down to the configured step and capped by risk, position notional and fee-inclusive cash. A final check rejects numerically over-budget fills as `NUMERIC_LIMIT_EXCEEDED`, rather than permitting a negative cash balance. No shorting, leverage, adding to positions or forced final liquidation is modeled.

The separate schema includes raw CSV SHA-256, normalized configuration, fills, closed trades, risk rejections, cash, marked position, fees, PnL, close equity and drawdown. Decimal calculations use a fixed precision of 28, independent of the caller's decimal context. Identical inputs and software yield identical output bytes. Open-position valuation uses the last close and does not assume exit fees or guarantee executable liquidation value. No profitability or statistical-significance claim follows from the report.

### Strict walk-forward evaluation

The same strict contract can evaluate fixed parameters over consecutive chronological windows:

```bash
python -m auraquant walk-forward --data examples/synthetic_evaluation.csv \
  --config examples/research_config.json --folds 5 --output walk-forward-report.json
```

`examples/synthetic_evaluation.csv` is a generated hourly series, not market data. Only `--data`, `--config`, `--folds` (default 5, minimum 2) and `--output` are accepted; at least `slow_window + 2 * folds` candles are required.

The first `slow_window` candles are never traded. The remaining candles are split into `folds` test windows that cover the tail exactly once; when the count does not divide evenly, earlier windows get one extra candle. Before each window, the preceding `slow_window` candles only seed the SMA state: they produce no orders, fills or equity, so a crossover on the last warmup candle is not executed at the first test open. Every fold starts flat with `initial_cash`; positions and balances never carry over, so fold returns must not be compounded into one equity curve. An open position at the end of a fold is marked at the last close, as in the strict backtest.

Each fold reports two passive references, both bought once at the first test open with fee-inclusive cash, held, and marked without an exit fee. `benchmark` is fully invested. `capped_benchmark` invests only `max_position_fraction` of capital, matching the strategy's exposure cap; this is an upper bound on the strategy's exposure, not its realized time in market, so neither reference is fully risk matched. The summary gives equal-weighted mean, median and worst fold return, the count of positive folds and the counts of folds beating each reference. Report `schema_version` 2 added `capped_benchmark` and `beating_capped_benchmark_folds`. Parameters are not optimized and no data are sealed as a protected holdout, so this evaluation is not out-of-sample evidence of an edge. The data hash covers the full input CSV.

## Tests

```bash
python3 -m pytest -q
```

The test suite uses local fixtures and does not require network access.
