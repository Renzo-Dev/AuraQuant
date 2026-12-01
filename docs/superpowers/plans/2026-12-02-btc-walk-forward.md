# BTC Walk-Forward Evaluation Implementation Plan

**Goal:** Add chronological out-of-sample evaluation for the fixed BTC SMA strategy.

**Spec:** `docs/superpowers/specs/2026-12-02-btc-walk-forward-design.md`

## Tasks

1. Add failing tests for chronological fold construction, warm-up history, fold-isolated execution, metrics, and invalid inputs.
2. Add walk-forward domain/report serialization and the fold evaluation function.
3. Expose `walk-forward` in the CLI using existing candle sources and configuration options.
4. Document the fixed-parameter evaluation and run focused/full tests plus offline CLI verification.
