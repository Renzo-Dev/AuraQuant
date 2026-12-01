# Completed Binance Candles Implementation Plan

**Goal:** Exclude unfinished market candles from public-data backtest and paper inputs.

**Spec:** `docs/superpowers/specs/2026-12-02-completed-binance-candles-design.md`

## Tasks

1. Add failing tests for current-candle filtering in latest and date-range loaders.
2. Capture one UTC cutoff per request, request an extra recent candle when possible, and filter by interval completion.
3. Document the behavior and run full offline tests, CLI smoke checks, and diff validation.

## Completion

All tasks are implemented and verified in the local feature branch.
