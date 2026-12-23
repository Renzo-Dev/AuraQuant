# Many small coins: design

Approved by the owner on 2026-12-23. Goal: find a demonstrable advantage where a small account is not at a
disadvantage, after 20 hypotheses on BTC and ETH failed. No orders, no keys.

## Data
Binance public archive (USDT-M perpetuals): monthly files of daily candles and funding, including delisted
contracts. Excluded: BTC, ETH, contracts on stablecoins, indices and non-crypto assets where identifiable by
name. 2026 files are stored apart and not evaluated until the exam.

## Rules (fixed before any run)
- Universe: on the first Monday 00:00 UTC of each month, the 50 contracts with the highest quote volume over the
  previous 30 days among those with at least 60 daily candles.
- Every Monday 00:00 UTC, using data up to Sunday's close, rank the universe:
  - A `funding`: long the 10 lowest, short the 10 highest by summed funding over 7 days;
  - B `strength`: long the 10 highest, short the 10 lowest by 28-day return.
- Each position is 5% of equity at the rebalance, so 50% long and 50% short. Trades fill at Monday's open.
- Costs per side: fee 5 bps, slippage 20 bps, on the traded difference. Funding is paid or received as recorded.
- A contract that stops trading is closed at its last close with a further 5% loss on the position.

## Proof, all required
1. 2021-2025: yearly return above the average effective federal funds rate (DFF) plus 3 points in at least 4
   of 5 years; max drawdown on daily closes below 20%.
2. Luck: total return above 97.5% of 1000 runs with 10 long and 10 short drawn at random from the same universe
   each week, same costs.
3. January-November 2026: one exam per rule, made only for a rule that passes 1 and 2, same yearly hurdle
   (scaled to the period) and drawdown limit.

Nothing is tuned after a failure.

## Approaches considered
1. Long and short baskets from a liquid universe (chosen): removes the market, gives many observations.
2. Spot plus perpetual on the highest funding: needs two trades per coin and spot listings.
3. A model over many features: too easy to overfit with the evidence available.
