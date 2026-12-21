# Historical evaluation for strict research mode

Date: 2026-12-17
Status: proposed design, approach approved; awaiting approval of concrete evaluation rules.

## Intent

Evaluate the strict stop-risk strategy across chronological windows and compare it with buy-and-hold. This adds evaluation capability, not evidence that any strategy is profitable. No parameter fitting, external API calls, or live trading.

## Approach

Extend strict mode through `walk-forward --data PATH --config PATH --folds N --output PATH`. Preserve legacy walk-forward, paper, --csv and backtest schemas. Alternatives: adapt legacy accounting to strict risk contracts (unnecessarily risks regression), or build a live paper loop (does not answer historical robustness). Chosen: share strict simulator and add an isolated evaluation coordinator.

## Partition and causal boundaries

Require integer folds >= 2 and at least `slow_window + 2*folds` candles. First `slow_window` candles are indicator warmup only. Split all remaining candles into contiguous nonoverlapping windows with lengths differing by at most one, earlier folds receiving remainders. Never shuffle, drop a tail or optimize parameters.

Every fold starts with initial_cash and no position, but receives up to slow_window immediately preceding closes as indicator history. Warmup updates only indicators, never equity/fills/cash. A crossover on the last warmup close does NOT create a pending order: only a signal on a test candle close may execute on the next test candle open. The first test close may create a crossover by comparison with the last warmup SMA pair. Final unexecuted signals and open positions are not transferred to another fold. End positions remain marked to market, without forced liquidation.

This is chronological fixed-parameter evaluation, not a protected holdout or a fitted walk-forward optimization. User-selected data/parameters can already embody selection bias; report that limitation explicitly.

## Benchmark

Each window benchmark buys once at its first open, applies configured adverse entry slippage and entry commission, and marks to each close. No stop, risk-budget or position-fraction restriction: this is an explicitly labeled fully invested passive reference, not a risk-matched strategy. Use configured quantity_step, floor affordable quantity; reject a numerically over-budget buy rather than allowing negative cash. If quantity is zero, benchmark remains cash and reports a rejection. No assumed exit costs. Same initial cash and exact test candles as the strategy.

## Report

Separate walk-forward schema with report_type, schema_version, package_version, full CSV hash and normalized config; chronological folds each include index, warmup start/end, test start/end/count, full strict strategy result and benchmark result. Full-data hash is explicitly dataset-level, not a hash of a serialized fold slice. Fold reports keep dataset hash with that declared scope. Summary: count, mean/median/worst strategy total_return, positive-strategy folds and folds strictly beating benchmark. Compute all in fixed Decimal context. Returns and drawdowns are fractions; financial values are strings. No compounded cross-fold portfolio return because capital is reset. Equal fold weighting is explicit even for unequal lengths.

## CLI safety and compatibility

Strict walk-forward permits only --data, --config, --folds, --output. Both input options required. Config is the sole source of risk/strategy/cost settings. Defaults to 5 folds, matching legacy CLI. Invalid lengths/counts return exit 2 without creating output. Preserve no-clobber publication and source-path protection. Strict backtest output stays unchanged.

## Acceptance

Tests pin deterministic boundaries and complete tail coverage; no warmup fills or first-test-open order; no position/cash transfer; parameter invariance; prefix causality under future test price mutation; insufficient history and invalid folds; benchmark hand accounting and tiny-step safety; identical CLI output bytes and no-clobber behavior. All existing tests must remain green. README explains comparison asymmetry and lack of sealed holdout.

## Real data boundary

No real historical dataset is currently established for this new mode. Synthetic fixtures are used for correctness only. A real-data study requires a separately identified dataset, provenance/licensing/completion checks and a pre-recorded configuration. Do not fetch market data, publish data, or present synthetic returns as real findings in this implementation.
