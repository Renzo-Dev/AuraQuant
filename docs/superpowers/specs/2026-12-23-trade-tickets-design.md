# Trade tickets: design

The owner asked on 2026-12-23 for concrete trades (buy or sell, entry, stop, target) about once every day or two.
The rule below was picked by Claude as the plainest textbook breakout, with round numbers, and written down before any
return was computed. It is the 24th idea tried on this history, so a pass would still need fresh data. No orders.

## Rule, daily candles of USDT perpetuals
- Coins: on the 1st of each month, the 20 most traded over the previous 30 days with at least 60 candles, BTC and
  ETH included, non-crypto contracts excluded.
- Signal after a day's close: close above the highest high of the previous 20 days is a buy; below the lowest low of
  the previous 20 days is a sell. No new signal in a coin already held. At most 10 positions; most traded first.
- Entry at the next day's open. ATR is the 14-day mean true range. Stop 2 ATR from entry, target 3 ATR.
- Exit at the stop, at the target, or at the close of the 10th day. If a day touches both, the stop counts. If a day
  opens beyond the stop, the open counts.
- Size: 1% of the account lost at the stop, at most 20% of the account in one position.
- Costs: 15 bps a side (fee 5, slippage 10), recorded funding, and 5% more if a contract stops trading.

## Proof on 2021-2025, all required
1. At least 3% a year after costs in at least 4 of 5 years. Interest on the free cash is not counted, so this equals
   the risk-free rate plus 3 points.
2. Max drawdown on daily closes below 20%.
3. Total above 97.5% of 1000 runs that enter on the same days, the same number of trades, in a random coin and a
   random direction, with the same exits, sizes and costs.
4. January-November 2026, one exam, only if 1-3 hold: same yearly rate scaled, same drawdown.

Also reported, without a threshold: trades per week, share of winners, mean result per trade in units of risk.
Nothing is tuned after a failure.

## Result, 2026-12-23: failed on 2021-2025, by drawdown alone

Numbers: `research/tickets/development-2021-2025.json`. The 2026 exam was not taken.

| Test | Needed | Got |
|---|---|---|
| Years with at least 3% | 4 of 5 | 5 of 5 (+21, +16, +10, +12, +17%) |
| Max drawdown | below 20% | 29% |
| Random runs beaten | 97.5% | 100% |

5.7 trades a week, 48% winners, mean result +0.066 of the risk per trade.

Diagnostics, which do not change the verdict:
- 300 trades were recomputed from the raw files by separate code; the 14 that differed did so by funding and, in one, by the delisting loss.
- Entering a day later leaves +12% in five years instead of +102%: the result depends on acting at once.
- Without the best 5% of trades the mean result is slightly negative; t over 28-day blocks is 1.44, which is weak.
- Double costs leave +47%. The same trades at half size give +51% with a 15% drawdown.

## Second version, written 2026-12-23 before the 2026 exam

The owner agreed to one change made after seeing 2021-2025: every trade at half size (0.5% of the account at the
stop, at most 10% in one position). Signals, stops, targets and costs are the same. Its 2021-2025 figures (+51%,
drawdown 15%) are therefore not evidence; the exam is. 29 share, fund and oil contracts first listed in 2026 were
excluded by name, without looking at any return.

Exam, once, 2026-01-01 to 2026-11-30. Pass: at least 2.75% after costs (3% a year scaled) and drawdown below 20%.
The share of random runs beaten is reported and must be at least 90% to call it better than luck in this one year.
If it passes, tickets are shown for a virtual account only. If it fails, the idea is closed.

### Exam result, 2026-12-23: passed

Numbers: `research/tickets/exam-2026.json`. Taken once; 2026 can no longer test this rule.

| Test | Needed | Got |
|---|---|---|
| Return, January-November | 2.75% | 9.7% |
| Max drawdown | below 20% | 11.2% |
| Random runs beaten | 90% | 92.1% |

283 trades, 49% winners. Bitcoin fell 32% in the period; sells made +10.5% and buys -0.8%. Diagnostics: +7.3%
entering a day late, +5.9% at double costs, the longest losing run was 18 trades. One random run in thirteen did
as well, and this was the 24th idea tried, so luck is not ruled out. Next: a virtual account on new days.

## Live tickets, from 2026-12-23
`src/auraquant/live.py` writes each day's signals to an append-only journal, and the virtual account is replayed from
it with the same code as the exam. Differences: the monthly list comes from contracts still trading that Binance
itself marks as coins; prices come from the futures API, with Bybit's price shown beside them but not used.
The account assumes entry at 00:00 UTC; `made_at` and `seen` in the journal record how late a ticket really was.
