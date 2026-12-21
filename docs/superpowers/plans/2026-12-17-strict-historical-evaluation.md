# Strict Historical Evaluation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add chronological fixed-parameter evaluation and a passive reference to strict offline research.
**Architecture:** Reuse strict simulator with optional indicator-only history; coordinate independent folds in research_evaluation.py. CLI opts into this path only with --data/--config.
**Tech Stack:** Python >=3.11, standard library, pytest.
**Spec:** docs/superpowers/specs/2026-12-17-strict-historical-evaluation-design.md

## Global Constraints
- Preserve all existing CLI schemas and commands, including strict backtest.
- Fixed Decimal context, no network, no live execution, no optimization.
- No warmup orders, shared positions or capital across folds.
- Keep uncommitted work; no commit/merge/push authorized.

## Review Focus
- Last warmup crossover must not execute at first test open (Task 1).
- Unequal partitions cover entire test tail exactly once (Task 2).
- Fine quantity steps cannot produce negative benchmark cash (Task 2).
- Decimal context changes must not affect fold summaries (Task 2).
- Invalid fold count, insufficient data and output aliases must not create reports (Task 3).

### Task 1: Indicator-only history
Files: modify src/auraquant/research_engine.py; create tests/test_research_evaluation.py.
Interface: simulate(candles, config, digest, *, history=()) -> dict; history updates last slow_window closes and previous SMA pair only.
- [ ] Write tests: warmup [3,2,1,4] with test [5,6] yields no warmup BUY; warmup [3,2,1] and test [4,5,6] yields BUY on second test bar only; accounting starts at initial_cash.
- [ ] Run tests to observe failure before change.
- [ ] Initialize indicator state from history without processing fills/signals/equity; preserve no-history behavior.
- [ ] Run complete pytest suite.

### Task 2: Benchmark and fold coordinator
Files: create src/auraquant/research_evaluation.py, extend tests/test_research_evaluation.py.
Interfaces: benchmark(candles, config) -> dict; run_walk_forward(candles, config, digest, folds=5) -> dict, both own fixed Decimal context.
- [ ] Write tests for hand arithmetic: capital 1000, open 100, fee 1%, quantity step 1 gives quantity 9, cash 91, fee 9, last close 110 gives equity 1081; no exit fee. Zero-size benchmark stays cash. Fine-step numeric rejection preserves nonnegative cash.
- [ ] Write tests for 12 bars, slow=3, folds=4 gives test sizes [3,2,2,2], starts [3,6,8,10], full coverage, no pretest fills, no cross-fold balances; invalid folds bool/1/too many rejected; summary mean/median/worst independently computed from hand-derived fold outcomes; hash scope dataset explicit; future changes leave prior fold unchanged; foreign Decimal context invariant.
- [ ] Observe missing functions fail, implement benchmark and deterministic divmod partition, full suite passes.

### Task 3: CLI and runnable delivery
Files: modify src/auraquant/cli.py and README.md; create examples/synthetic_evaluation.csv; extend evaluation tests.
- [ ] Write failing CLI tests for strict walk-forward reproducibility, no-clobber, insufficient history, invalid fold count, --config without --data, rejected legacy flags and source-path aliases.
- [ ] Add --data/--config to walk-forward and allow --folds in strict whitelist only for that command. Dispatch to coordinator; share existing input validation and report writer.
- [ ] Add clearly synthetic hourly sample with sufficient bars for default 5 folds; document warmup semantics, capital reset, passive-reference asymmetry and no protected-holdout claim.
- [ ] Run pytest, compileall, actual CLI twice and compare bytes; fresh independent review then regression-driven fix pass. Report evidence, decisions and limitations.

## Self-review
All design requirements mapped above; interfaces preserve existing default arguments and schema. User authorized autonomous execution; no approval handoff needed. No real historical data study claimed.
