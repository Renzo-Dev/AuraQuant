# Exclude In-Progress Binance Candles

**Status:** Implemented locally on `feat/btc-backtest-paper`
**Date:** 2026-12-02

## Goal

Prevent a live, still-forming Binance candle from being treated as a final close by backtests and simulated paper runs.

## Behavior

- Both public Binance candle loaders return only candles whose next interval boundary is at or before one UTC observation time captured for the request.
- This applies to both recent-window requests and historical ranges, including ranges whose end lies in the future.
- The latest-window loader requests one extra candle, up to Binance's 1,000-row cap, so filtering the forming candle usually preserves the requested number of completed candles.
- Candle interval boundaries use the existing interval-aware logic, including monthly candles.
- CSV input remains unchanged: it is an explicit caller-supplied dataset and does not carry provider completion metadata.
- If no completed candles remain, the caller receives an empty result and the command reports the existing clear empty-input error.
- The change adds no credentials, private endpoints, or live order path.

## Validation

- Offline tests freeze the observation time and cover the exact interval boundary, recent loader lookback, historical range filtering, and monthly interval handling.
- The full suite remains network independent.
