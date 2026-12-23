# Trend confirmed by world risk: design

## Intent
The owner wants trading signals for BTC and ETH whose advantage is demonstrated, combining price maths
with geopolitics and other news that moves crypto. Agreed in conversation on 2026-12-23.

## Rule (fixed before any run)
At each UTC day close: LONG if the 28-day return is positive and world risk is below its usual level;
SHORT if the return is negative and risk is above it; otherwise flat. Size, costs and the 28-day window
are those of H-010/H-106.

World risk is a percentile: the latest 7-day mean of a series against its 7-day means over the previous
365 days. "Above usual" is a score over 0.5. Values are used only after a publication lag.

| Series | Meaning | Lag, days |
|---|---|---|
| GPRD | newspaper geopolitical risk (Caldara, Iacoviello) | 8 |
| USEPUINDXD | US policy uncertainty | 3 |
| VIXCLS | stock market fear | 3 |
| DTWEXBGS | broad dollar | 11 |

Variants: `geo` uses GPRD only; `composite` averages the four percentiles with equal weights.

## Approaches
1. Trend and risk must agree (chosen by the owner): simple, one threshold, no fitting.
2. Risk alone sets direction: ignores the maths the owner asked for.
3. A language model scores headlines: no history of our own yet, so it cannot be tested.

## Proof, all required
1. 2020-2025: criterion v3 (4 of 5 folds, worst fold >= -3%, mean above the matched benchmark).
2. Mean fold return above plain trend on the same folds (H-010, H-106).
3. Luck: the risk series is shifted circularly by every whole number of days from 30 to n-30. The real mean
   must exceed at least 97.5% of the shifted ones (two variants per asset, hence not 95%).
4. January-November 2026: one holdout read per hypothesis, made whatever the history shows, because the
   owner asked to see 2026. Neither trend nor risk was run on 2026, but carry was, so prices are partly known.

December 2026 and today are shown day by day as illustration, not evidence. No parameter is changed after a
failure. Known optimism: the indices are used as published today, including later revisions.

## Non-goals
Order placement, API keys, language-model scoring. New headlines (SEC, CFTC, Bank of Japan, crypto media)
are collected and shown, and do not affect the signal.
