# Cash and carry on dated futures: design

Approved by the owner on 2026-12-23. Buy the coin, sell a dated future that trades above it, hold to delivery.
Unlike perpetual carry, the gain is known at entry. No orders, no keys. Written before any return was computed.

## Data
Binance public archive: daily trade and mark candles of quarterly USDT-M futures on BTC and ETH, plus the spot
4h candles already in `research/data`. Only files up to 2025-12 are downloaded before the exam.

## Rule
- Half of the equity goes to each coin, reset on 1 January. One position per coin at a time.
- When flat, each day at 00:00 UTC, using the previous day's closes, consider contracts with at least 14 days to
  delivery and at least 1m USDT of volume on the previous day. Take the one with the highest net yearly yield on
  the whole sleeve: `(2/3 * basis - 2/3 * 0.50%) * 365 / days`. Enter at the day's opens only if this exceeds the
  federal funds rate (known three days earlier) by 3 points.
- A sleeve holds 2/3 in the coin and 1/3 as margin for an equal short. If margin falls below 25% of the short at a
  daily open, both legs are cut back to 2/3 and 1/3, with costs.
- Liquidation: if the day's highest mark price leaves margin at or below 5% of the short, the short is closed
  there, losing all its margin, and the coin is sold at that day's spot close.
- Delivery at 08:00 UTC at the spot price; the coin is sold then. The next entry is on a later day.
- Costs: spot fee 10 bps and slippage 5 bps a side; future fee 5 bps and slippage 10 bps a trade; delivery 5 bps.
- Money outside a position earns the federal funds rate; money inside earns nothing else.

## Proof, all required
"Excess" is the year's return minus the average federal funds rate.
1. 2021-2025: mean yearly excess at least 3 points.
2. Without the best year, mean excess at least 1 point, so that one bull year cannot carry the result.
3. No year with an excess below -1 point; max drawdown at daily opens below 10%; no liquidation.
4. January-November 2026, one exam, only if 1-3 hold: excess of at least 3 points a year scaled to the period,
   same drawdown and liquidation limits.

The yearly "4 of 5" test of the cross-section is not used: this rule deliberately stays out when the premium is
small, and such a year equals the risk-free rate. It was known beforehand that premiums were large in 2021, which
is the reason for test 2. Nothing is tuned after a failure.

## Not covered
Exchange failure, USDT losing its peg, taxes, and whether the owner may trade these contracts.
Passing allows only a shadow record, not real money.

## Approaches considered
1. Hold to delivery (chosen): no forecast, fewest trades.
2. Trade the premium itself, leaving early: more trades and needs a forecast.
3. Coin-margined contracts: no liquidation when fully covered, but no idle-cash choice and margin in the coin.

## Result, 2026-12-23: failed on 2021-2025

Numbers: `research/dated/development-2021-2025.json`. The 2026 exam was not taken.

| Test | Needed | Got |
|---|---|---|
| Mean yearly excess | 3 points | 1.5 |
| Mean excess without the best year | 1 point | 0.97 |
| Worst year's excess | -1 point | -0.7 |
| Max drawdown | below 10% | 5.0% |
| Liquidations | 0 | 0 |

Diagnostics, which do not change the verdict: 16 trades, all delivered, in a position 39% of the time. In 2021 the
premium at entry was worth about 7.6% by hand accounting, but the replay earned 2.7%: rallies forced 14 cut backs
while the premium was at its widest, so shorts were bought back at a loss. With unlimited margin, which nobody
has, the mean excess would be 2.8 points, still below the bar.
