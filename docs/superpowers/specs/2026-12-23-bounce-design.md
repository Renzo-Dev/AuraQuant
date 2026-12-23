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
