# Historical evaluation execution ledger
Plan: docs/superpowers/plans/2026-12-17-strict-historical-evaluation.md
Existing isolated worktree research-mvp verified. User instructed autonomous execution.
Pre-flight: Task 1 optional history consumed by Task 2; default empty preserves existing backtest output. Task 2 run_walk_forward consumed by Task 3 CLI. No conflicts.
Ruling: no separate spec-check subagent because user authorized direct implementation; one fresh final code review retained. Cost: design ambiguities caught later by tests/review.
Tasks 1-2: complete (indicator-only history; benchmark and divmod fold coordinator).
Task 3: CLI test RED (walk-forward lacked --data/--config) -> GREEN after adding strict args to walk-forward, --folds whitelisted for that command only, dispatch to research_evaluation.run_walk_forward. Added examples/synthetic_evaluation.csv (60 generated hourly bars) and README section. Full suite 103/103, compileall and diff check pass, two CLI runs byte-identical. Probes: --folds rejected in strict backtest, --folds 1 rejected, symlinked output alias rejected without touching input. No commits performed.
