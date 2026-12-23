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

Configuration keys are demonstrated in `examples/research_config.json`. Windows and timeframe are positive integers with `fast_window < slow_window`. Financial values must be JSON strings. Capital and quantity step must be positive; risk, position and stop fractions must lie strictly between zero and one. Fee and slippage are basis points in `[0, 10000)`. Unknown and duplicate keys are rejected. The optional integer `trend_filter_window` (at least `slow_window`) allows a crossover entry only when the signal close is above the simple average of that many closes; with too little history, entries are blocked. It never forces an exit. Walk-forward warmup becomes the larger of the slow and trend windows. Reports omit the key when it is unset, so earlier reports stay byte-identical.

SMA crossings on completed closes execute at the next open. The first full SMA pair only initializes the strategy. A fixed stop is based on the slipped entry price; an existing stop crossed at the next open fills from that open before any pending signal. Otherwise an intrabar stop uses the stop reference price, including on the entry candle. Adverse slippage and fees apply on both sides. Stop gap losses can exceed the sizing budget. Quantity is rounded down to the configured step and capped by risk, position notional and fee-inclusive cash. A final check rejects numerically over-budget fills as `NUMERIC_LIMIT_EXCEEDED`, rather than permitting a negative cash balance. No shorting, leverage, adding to positions or forced final liquidation is modeled.

The separate schema includes raw CSV SHA-256, normalized configuration, fills, closed trades, risk rejections, cash, marked position, fees, PnL, close equity and drawdown. Decimal calculations use a fixed precision of 28, independent of the caller's decimal context. Identical inputs and software yield identical output bytes. Open-position valuation uses the last close and does not assume exit fees or guarantee executable liquidation value. No profitability or statistical-significance claim follows from the report.

### Volatility-targeted exposure

A config with `"strategy": "vol_target"` (see `research/configs/vol-target-10-30d.json`) switches the strict simulator to a long-only target-weight strategy. At the last bar close of each UTC day, the target weight is `min(max_position_fraction, target_volatility / realized volatility)`. Realized volatility is the annualized sample standard deviation of the last `vol_window` close-to-close returns. The order executes at the next open, sized against the cost-inclusive price so the post-trade weight stays within the target, and only if the target quantity differs from the current one by more than `rebalance_band`. Warmup history (`vol_window + 1` closes) never trades. A very large `target_volatility` gives a constant-weight rebalanced control. Reports add `average_exposure`; `closed_trades` is empty because positions are adjusted rather than opened and closed.

### Funding carry

A config with `"strategy": "carry"` (see `research/configs/carry-always.json`) simulates a cash-and-carry: long spot and short an equal quantity of the USDT-M perpetual, with `margin_fraction` of capital held as 1x futures margin. Each bar settles funding at its open on the short held into it, executes pending orders with each leg at its own price, fees and slippage, then checks liquidation against the perpetual high. A liquidation loses the whole margin and the unhedged spot is sold at the next open. At each UTC day close the strategy decides to enter, exit (optional filter: mean of the last `funding_window` payments above `funding_threshold`) or rebalance when the margin ratio leaves the `rebalance_band`. A rebalance closes and reopens both legs, which is conservative on costs. Not modeled: exchange default, auto-deleveraging, mark price differences, and yield on idle margin.

Carry runs only through `research run` / `research holdout` with `--futures` and `--funding`, against datasets sealed by `research epoch`. Epoch 2 seals BTCUSDT perpetual candles and funding for the same development and holdout periods as the spot seal. Download them with `research fetch --market futures` and `--market funding`.

When an epoch also seals mark price candles (`research fetch --market mark`, `--mark`), liquidation and funding use the mark price, as Binance does. Without them the simulator falls back to trade prices, where a single wick can liquidate a short that the exchange would have kept (ETHUSDT, 2020-03-13).

### Strict walk-forward evaluation

The same strict contract can evaluate fixed parameters over consecutive chronological windows:

```bash
python -m auraquant walk-forward --data examples/synthetic_evaluation.csv \
  --config examples/research_config.json --folds 5 --output walk-forward-report.json
```

`examples/synthetic_evaluation.csv` is a generated hourly series, not market data. Only `--data`, `--config`, `--folds` (default 5, minimum 2) and `--output` are accepted; at least `slow_window + 2 * folds` candles are required.

The first `slow_window` candles are never traded. The remaining candles are split into `folds` test windows that cover the tail exactly once; when the count does not divide evenly, earlier windows get one extra candle. Before each window, the preceding `slow_window` candles only seed the SMA state: they produce no orders, fills or equity, so a crossover on the last warmup candle is not executed at the first test open. Every fold starts flat with `initial_cash`; positions and balances never carry over, so fold returns must not be compounded into one equity curve. An open position at the end of a fold is marked at the last close, as in the strict backtest.

Each fold reports two passive references, both bought once at the first test open with fee-inclusive cash, held, and marked without an exit fee. `benchmark` is fully invested. `capped_benchmark` invests only `max_position_fraction` of capital, matching the strategy's exposure cap; this is an upper bound on the strategy's exposure, not its realized time in market, so neither reference is fully risk matched. The summary gives equal-weighted mean, median and worst fold return, the count of positive folds and the counts of folds beating each reference. Report `schema_version` 2 added `capped_benchmark` and `beating_capped_benchmark_folds`. Parameters are not optimized and no data are sealed as a protected holdout, so this evaluation is not out-of-sample evidence of an edge. The data hash covers the full input CSV.

## Hypothesis registry and sealed holdout

`auraquant research` keeps an append-only record of every hypothesis and every attempt, and guards a holdout period that is evaluated once per hypothesis. Design: `docs/superpowers/specs/2026-12-21-experiment-registry-holdout-design.md`.

```bash
python -m auraquant research status                      # hypotheses, attempts, holdout budget
python -m auraquant research hypothesis --file research/hypotheses/H-002.json
python -m auraquant research run --id H-002 --config research/configs/x.json \
  --data research/data/btcusdt-4h-2020-03-2025.csv
python -m auraquant research freeze --id H-002 --config research/configs/x.json
python -m auraquant research holdout --id H-002 --data ~/.local/share/auraquant/holdout/btcusdt-4h-2026-01-11.csv
python -m auraquant research verify
```

- A hypothesis states its decision criterion before any run. The default requires beating the capped buy-and-hold in at least 4 of 5 folds, no fold worse than -3%, and a mean fold return strictly above the capped reference. A hypothesis may tighten these rules but never loosen them.
- Criterion v2 (the default since the policy record of 2026-12-21) keeps the thresholds but compares each fold with buy-and-hold sized, by deterministic bisection, to the largest allocation whose max drawdown does not exceed the strategy's own. `research policy --criterion-version N --reason TEXT` moves the default forward only; earlier hypotheses keep the criterion they were registered with.
- Criterion v3 (default since the second policy record of 2026-12-21) compares each fold with a constant weight rebalanced at each UTC day close with a 20% band, the largest such weight whose max drawdown stays within the strategy's. A timing strategy must beat plain rebalancing, not just a drifting buy-and-hold.
- `run` accepts only the sealed development file (hash checked) and records each attempt, numbered within its family. Results that miss the criterion are recorded too.
- `freeze` fixes a config that already has a development run. After that, `holdout` evaluates the frozen config once. The read is recorded before the report is written, and a budget limits reads per epoch. Verdicts are computed, not interpreted.
- Every record carries its own SHA-256 and the previous record's, and the manifest is hashed into the epoch record. Edits are detectable but not prevented: a single local user can rewrite any file, so the committed git history is the anchor. Opening the holdout file by hand defeats the purpose and cannot be detected.
- `research fetch` downloads public Binance candles as strict CSV and prints only the count and hash, so a holdout can be sealed without viewing it.

Committed: `research/manifest.json`, `research/registry.jsonl`, hypotheses and configs. Not committed: `research/data/` and full reports in `research/runs/`, which are reproducible from the data and recorded hashes. Binance 4h history has gaps up to 2020-02-19, so the development period starts at 2020-03-01.

## Shadow mode

`auraquant forward` records what frozen carry configs would do on new data (carry and momentum; `--root research/shadow-trend` holds the momentum plan). The go/no-go rule, fixed before any forward result, is in `research/REVIEW_RULES.md`. It uses public endpoints only and never places orders.

```bash
python -m auraquant forward tick    # record newly completed 4h bars
python -m auraquant forward status
```

The plan (`research/shadow/plan.json`) fixes the start date and configs; the log is hash-chained to it. Decisions recorded more than one bar after their time are flagged `late`. None of the tracked configs passed a holdout: this collects unseen data, it is not a trading signal. To run it unattended, schedule `tick` a few minutes after each 4h close (UTC 00:05, 04:05, …).

## Signals

`python -m auraquant signals` computes, once per UTC day, the direction of the news-confirmed trend for BTC and ETH, stores it in `~/.local/share/auraquant/`, and shows a popup when it changes. Reading the geopolitical index needs `xlrd` on `PYTHONPATH`. The rule failed its tests (H-011, H-012, H-107, H-108): the output is information, not a proven edge.

## Risk gate

`auraquant.risk.check` judges an order against the portfolio limits in `risk-limits.json`: net exposure 20% of equity, gross 100%, drawdown 10% (asks the caller to halt), daily loss 2%, data older than 15 minutes. Orders that only reduce risk are always allowed. Nothing calls it yet: there is no execution path, and recorded research results do not use it.

## News and macro collection

`python -m auraquant feeds` appends Fed and ECB press releases, White House releases, BBC world news, CoinDesk headlines and six FRED series to `~/.local/share/auraquant/feeds/journal.jsonl`, each with the time it was first seen; revised values are appended, not overwritten. Rows marked `backfill` came with a source's first fetch and must not be treated as known at that time. Nothing analyses this data yet.

`python -m auraquant watch` shows a Windows popup when a source has not been fetched for 6 hours or a shadow journal has no record for 9 hours, at most once a day per problem. It cannot report that the machine or cron itself is off. The same run rewrites a local page, `~/.local/share/auraquant/dashboard.html`.

## Tests

```bash
python3 -m pytest -q
```

The test suite uses local fixtures and does not require network access.
