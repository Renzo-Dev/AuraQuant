# Bounce and liquidation cascade: design

The owner asked for both on 2026-12-23. Ideas 25 and 26 on this history. Written before any return was computed, with
round numbers. No orders. Same coins, candles, costs, size (half: 0.5% at the stop, at most 10% in one position), limit of
10 positions and exit order inside a day as in the trade tickets design.

## Rules
- A `bounce`: a coin's close moved at least 2 ATR from the previous close in one day, ATR being the 14-day mean true range
  before that day. Trade against the move at the next open: buy after a fall, sell after a rise.
- B `cascade`: the same, only if open interest in coins also fell by at least 10% between the first and the last record of
  that day. Real liquidation records are not published for the past; a sharp move together with vanishing positions
  is the trace they leave. A day without open interest data gives no signal.
- Exits for both, in 14-day ATR that includes the day of the move: stop 2, target 2, or the close of the 3rd day.

## Proof, all required, for each rule
1. At least 3% a year after costs in at least 4 of 5 years for A (2021-2025) and 3 of 4 for B (2022-2025, because the
   archive of open interest starts in December 2021).
2. Max drawdown below 20%.
3. Total above 97.5% of 1000 runs with a random coin and side on the same days, same counts and exits.
4. Only then one exam on January-November 2026: at least 2.75%, drawdown below 20%, above 90% of random runs.

Nothing is tuned after a failure. A rule that passes goes to a virtual account, not to the demo or real one.

## Result, 2026-12-23: both failed on 2021-2025

Numbers: `research/bounce/`. The 2026 exam was not taken for either.

| | Bounce | Cascade |
|---|---|---|
| Total after costs | -34% (5 years) | -5% (4 years) |
| Years with at least 3% | 0 of 5 | 0 of 4 |
| Max drawdown | 36% | 9% |
| Random runs beaten | 0% | 3% |
| Trades | 512 | 70 |

The bounce lost to every random run: after a sharp day these coins tended to go on, which agrees with the breakout
rule. Open interest was found for 388 of 390 sharp days. This says nothing about bounces within minutes or hours, or
about live liquidation feeds, which daily candles cannot show.

## Averaging down, an illustration asked for by the owner
`research/bounce/averaging_illustration.py`: 1/20 of the account per coin in five parts, one more part at each 10%
fall, everything sold 5% above the average price, no stop. 99.7% of 2426 closed trades won, yet the account fell by
56% at worst, lost 49% in 2022 and 11% in 2025, and ended with 20 open positions at -64% on average. The total of
+510% comes from 2021 (+477%); the four years after it add about 6% together. Not a candidate rule.
