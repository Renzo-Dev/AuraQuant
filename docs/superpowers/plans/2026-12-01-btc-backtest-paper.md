# BTC/USDT Backtest and Paper MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a dependency-light Python CLI that runs reproducible BTC/USDT 4-hour backtests and simulated Paper reports without credentials or order submission.

**Architecture:** Keep a small pure-Python domain core for candles, signals, fills, accounting, and reports. Put data acquisition behind a provider interface so CSV fixtures and Binance public klines use the same backtest path. Keep CLI parsing and JSON serialization at the edge; no private exchange client exists in this slice.

**Tech Stack:** Python 3.11+, standard library runtime, pytest for tests.

**Spec:** `docs/superpowers/specs/2026-12-01-btc-backtest-paper-design.md`

## Global Constraints

- Python runtime is 3.11 or newer.
- Runtime dependencies are standard-library only; pytest is a development dependency.
- Default instrument is BTCUSDT, default interval is 4h, and default strategy is long-only SMA crossover with fast=20 and slow=50.
- Every signal executes no earlier than the next candle open.
- Default fee rate is 0.001 and default adverse slippage is 0.0005; every report records the active values.
- No API key, private account endpoint, order endpoint, leverage, margin, shorting, or live execution code is added.
- Fixed local fixtures must be sufficient for the full test suite; tests do not depend on network availability.

---

### Task 1: Create the Python package and domain test fixtures

**Files:**
- Create: `pyproject.toml`
- Create: `src/auraquant/__init__.py`
- Create: `src/auraquant/domain.py`
- Create: `tests/conftest.py`
- Create: `tests/test_domain.py`

**Interfaces:**
- `Candle(open_time: datetime, open: Decimal, high: Decimal, low: Decimal, close: Decimal, volume: Decimal)` validates UTC time, positive OHLC values, and non-negative volume.
- `Trade(side: str, signal_time: datetime, fill_time: datetime, price: Decimal, quantity: Decimal, fee: Decimal)` stores one simulated fill.
- `RunConfig(initial_cash: Decimal, fee_rate: Decimal, slippage_rate: Decimal, fast_window: int, slow_window: int, allocation_fraction: Decimal)` validates non-negative rates, positive windows, fast < slow, and allocation in (0, 1].

- [ ] **Step 1: Write the failing tests**

  Add tests that reject naive datetimes, non-positive candle prices, invalid windows, and invalid allocation fractions, while accepting a valid UTC candle and config.

- [ ] **Step 2: Run the focused tests to verify the expected failure**

  Run: `python -m pytest tests/test_domain.py -q`
  Expected: FAIL because the package and domain types do not exist.

- [ ] **Step 3: Implement the minimal domain types**

  Use frozen dataclasses and `Decimal`. Normalize no values silently; raise `ValueError` with field names for invalid input.

- [ ] **Step 4: Run the focused tests**

  Run: `python -m pytest tests/test_domain.py -q`
  Expected: PASS.

- [ ] **Step 5: Commit the domain slice**

  Run: `git add pyproject.toml src tests && git commit -m "feat: add backtest domain types"`

### Task 2: Add candle loading and validation

**Files:**
- Create: `src/auraquant/data.py`
- Create: `tests/fixtures/btcusdt-4h.csv`
- Create: `tests/test_data.py`

**Interfaces:**
- `load_csv(path: Path) -> list[Candle]` parses the documented CSV header and returns strictly increasing UTC candles.
- `load_binance_klines(symbol: str, interval: str, limit: int, timeout: float = 10.0) -> list[Candle]` calls only the public market-data endpoint and parses its kline rows.
- `validate_candles(candles: Sequence[Candle]) -> list[Candle]` returns a validated copy or raises `ValueError` for duplicates/out-of-order rows.

- [ ] **Step 1: Write the failing tests**

  Cover fixture parsing, millisecond timestamps, duplicate timestamps, out-of-order rows, malformed numeric fields, and the Binance interval/symbol request builder without making a network call.

- [ ] **Step 2: Run the focused tests to verify failure**

  Run: `python -m pytest tests/test_data.py -q`
  Expected: FAIL because the loader functions do not exist.

- [ ] **Step 3: Implement CSV parsing and pure validation**

  Parse with `csv.DictReader`, require exactly the six documented columns, convert numeric fields to `Decimal`, and use `urllib.request` only in the provider function.

- [ ] **Step 4: Run the focused tests**

  Run: `python -m pytest tests/test_data.py -q`
  Expected: PASS.

- [ ] **Step 5: Commit the data slice**

  Run: `git add src/auraquant/data.py tests/fixtures tests/test_data.py && git commit -m "feat: add candle loaders"`

### Task 3: Implement SMA signals and event-driven backtest

**Files:**
- Create: `src/auraquant/strategy.py`
- Create: `src/auraquant/backtest.py`
- Create: `tests/test_strategy.py`
- Create: `tests/test_backtest.py`

**Interfaces:**
- `sma(values: Sequence[Decimal], window: int) -> list[Decimal | None]` returns `None` until a complete window exists.
- `generate_signals(candles: Sequence[Candle], fast_window: int, slow_window: int) -> list[Signal]` emits deterministic buy/sell crossover signals with candle timestamps.
- `run_backtest(candles: Sequence[Candle], config: RunConfig, mode: str = "backtest") -> BacktestReport` executes signals at the following candle open, applies adverse slippage and fees, marks equity at closes, and returns trades/equity/drawdown metrics.

- [ ] **Step 1: Write failing strategy tests**

  Test that SMA warm-up emits no signals, an upward crossover emits one buy, a downward crossover emits one sell, and equal SMA values do not create repeated signals.

- [ ] **Step 2: Run strategy tests to verify failure**

  Run: `python -m pytest tests/test_strategy.py -q`
  Expected: FAIL because strategy functions do not exist.

- [ ] **Step 3: Implement SMA and crossover generation**

  Use only completed closes. Return signal timestamps; do not calculate execution prices in the strategy module.

- [ ] **Step 4: Run strategy tests**

  Run: `python -m pytest tests/test_strategy.py -q`
  Expected: PASS.

- [ ] **Step 5: Write failing backtest tests**

  Assert next-open execution, long-only behavior, exact fee/slippage impact, final equity, and maximum drawdown on a small fixture.

- [ ] **Step 6: Run backtest tests to verify failure**

  Run: `python -m pytest tests/test_backtest.py -q`
  Expected: FAIL because `run_backtest` does not exist.

- [ ] **Step 7: Implement the minimal accounting engine**

  Maintain quote cash and base quantity as `Decimal`; buy with `open * (1 + slippage_rate)` and sell with `open * (1 - slippage_rate)`. Apply fees to filled notional, never spend more than available cash, and record every trade.

- [ ] **Step 8: Run backtest tests**

  Run: `python -m pytest tests/test_backtest.py -q`
  Expected: PASS.

- [ ] **Step 9: Commit the strategy/backtest slice**

  Run: `git add src/auraquant/strategy.py src/auraquant/backtest.py tests/test_strategy.py tests/test_backtest.py && git commit -m "feat: add deterministic BTC backtest"`

### Task 4: Add JSON reports and CLI backtest/paper commands

**Files:**
- Create: `src/auraquant/report.py`
- Create: `src/auraquant/cli.py`
- Create: `src/auraquant/__main__.py`
- Create: `tests/test_cli.py`
- Modify: `README.md`

**Interfaces:**
- `report_to_dict(report: BacktestReport) -> dict[str, object]` produces stable JSON-compatible keys and decimal strings.
- `main(argv: Sequence[str] | None = None) -> int` supports `backtest` and `paper` subcommands, CSV input, public Binance input, strategy/cost overrides, and `--output`.

- [ ] **Step 1: Write failing CLI tests**

  Run the CLI against the local fixture and assert exit code 0, `mode`, symbol, interval, final equity, trade count, and no credential requirement. Add a malformed CSV test with exit code 2 and a readable error.

- [ ] **Step 2: Run CLI tests to verify failure**

  Run: `python -m pytest tests/test_cli.py -q`
  Expected: FAIL because the CLI and report serializer do not exist.

- [ ] **Step 3: Implement stable report serialization**

  Serialize timestamps as UTC ISO-8601 strings and all Decimal values as strings to avoid floating-point output drift. Include config, source, metrics, and trade ledger.

- [ ] **Step 4: Implement argument parsing and command dispatch**

  Use `argparse`. `backtest` chooses CSV when `--csv` is present, otherwise public klines. `paper` uses the same engine with `mode="paper"` and source metadata; neither command imports a private trading client.

- [ ] **Step 5: Run CLI tests**

  Run: `python -m pytest tests/test_cli.py -q`
  Expected: PASS.

- [ ] **Step 6: Document setup and safety**

  Update README with a virtual environment, editable install, offline fixture example, public-data example, output interpretation, and an explicit statement that the commands never submit orders.

- [ ] **Step 7: Commit the CLI slice**

  Run: `git add src/auraquant/report.py src/auraquant/cli.py src/auraquant/__main__.py tests/test_cli.py README.md && git commit -m "feat: add backtest and paper CLI"`

### Task 5: Full verification and handoff

**Files:**
- Modify: `pyproject.toml`
- Modify: `README.md`

- [ ] **Step 1: Run the complete test suite**

  Run: `python -m pytest -q`
  Expected: all tests pass with no network access.

- [ ] **Step 2: Run the offline CLI smoke test**

  Run: `python -m auraquant backtest --csv tests/fixtures/btcusdt-4h.csv`
  Expected: valid JSON report with mode `backtest` and no private credentials requested.

- [ ] **Step 3: Run the paper command against a short public window if network is available**

  Run: `python -m auraquant paper --symbol BTCUSDT --interval 4h --limit 100`
  Expected: valid JSON report with mode `paper`; if the provider is unavailable, the command exits clearly without changing local state.

- [ ] **Step 4: Verify repository state and safety**

  Run: `git status --short --branch` and `rg -n "api[_-]?secret|createOrder|placeOrder|withdraw" src tests README.md`
  Expected: only the feature branch is modified, no secrets are present, and no private order/withdrawal path exists.

- [ ] **Step 5: Commit final metadata**

  Run: `git add pyproject.toml README.md docs/superpowers && git commit -m "docs: define BTC backtest MVP"`

---
