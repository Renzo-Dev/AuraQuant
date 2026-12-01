# BTC Historical Range and Benchmark Implementation Plan

**Goal:** Fetch long public BTC candle ranges from Binance and compare SMA results with buy-and-hold.

**Spec:** `docs/superpowers/specs/2026-12-02-btc-history-benchmark-design.md`

## Tasks

1. Add failing tests for optional Binance `startTime`/`endTime` URL parameters and multi-page range loading.
2. Implement validated timestamp bounds, UTC half-open range filtering, interval-aware pagination, and no-duplicate concatenation.
3. Add a buy-and-hold report with the same initial cash, allocation, fee, and slippage; mark it to market through the final close.
4. Add backtest-only `--start-time` / `--end-time` options and serialize the benchmark.
5. Document date-range usage and run focused tests, the full suite, CLI smoke checks, and static safety scans.
