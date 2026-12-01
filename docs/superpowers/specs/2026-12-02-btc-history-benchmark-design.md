# BTC Historical Range and Buy-and-Hold Benchmark

**Status:** Implemented locally on `feat/btc-backtest-paper`
**Date:** 2026-12-02

## Goal

Make a BTC strategy backtest useful over a multi-year period and show its result beside a passive BTC buy-and-hold result for the same candles.

## Behavior

- `backtest --start-time <ISO-8601> --end-time <ISO-8601>` fetches public Binance Spot klines in the half-open UTC range `[start, end)`.
- Both timestamps must include a timezone and the end must be later than the start. Date-range input is mutually exclusive with `--csv` and is not available on `paper`.
- The loader pages with Binance's public `startTime` and `endTime` parameters, advancing from the last returned candle's open time. It validates candle ordering and the requested interval across all pages.
- Binance limits a Kline request to 1,000 rows; the loader uses that maximum for each page. The endpoint's `endTime` is inclusive, so the exclusive CLI end is sent as `end - 1 ms` and results are filtered to `[start, end)`.
- Every report includes a `buy_and_hold` benchmark. It buys at the first candle open using the same starting balance, allocation, fee, and adverse-slippage settings as the strategy, then marks equity at each candle close. It includes the entry fee, does not assume a final liquidation, and reports final equity, return, drawdown, and fees.
- CSV and latest-window CLI behavior stay available. No credentials, private API, or order path is added.

## Validation

- Offline tests cover Binance URL range parameters, a multi-page response without duplicate candles, malformed bounds, interval handling, buy-and-hold costs and drawdown, CLI timestamp parsing, and report serialization.
- The suite remains independent of network access.

## API reference

Binance Spot Kline/Candlestick endpoint: [official documentation](https://developers.binance.com/en/docs/catalog/core-trading-spot-trading/api/rest-api/market#klinecandlestick-data).
