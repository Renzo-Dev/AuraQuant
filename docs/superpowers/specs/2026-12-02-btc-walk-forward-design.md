# BTC Walk-Forward Evaluation

**Status:** In progress on `feat/btc-backtest-paper`
**Date:** 2026-12-02

## Goal

Measure the fixed SMA strategy on chronological test windows after an indicator warm-up period, while making each window independent and keeping all execution simulated.

## Behavior

- `walk-forward` accepts the same candle sources and fixed strategy/cost settings as `backtest`, plus `--folds` (default 5).
- The first `slow_window` candles are warm-up only. The remaining candles are split into chronological, non-overlapping test folds; each fold must have at least two candles.
- All earlier candles may provide SMA history for a fold. Signals can fill only inside that fold. Signals generated on its final candle are not filled outside the fold.
- Every fold starts with the configured initial cash and no position. Trades, equity, drawdown, fees, and its buy-and-hold benchmark use only that fold's candles.
- Per-fold `test_start` and `test_end` report the open times of the first and last evaluated candles, respectively; both bounds are inclusive.
- Strategy parameters remain fixed across all folds. This command evaluates out-of-sample behavior; it does not tune or optimize parameters.
- The JSON includes per-fold results and summary measures: mean and median strategy return, worst-fold return, positive folds, benchmark-beating folds, and completed trades.
- At least two folds are required. Inputs need at least `slow_window + 2 * folds` candles so every test fold contains two candles after warm-up.
- No credentials, private API, or live-order path is added.

## Validation

- Offline tests cover fold boundaries, warm-up-only history, independent fold accounts, metrics and benchmark scope, insufficient data, CLI output, and fixed settings.
- The full test suite and an offline CLI smoke test do not require network access.
