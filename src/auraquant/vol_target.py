"""Volatility-targeted long-only spot exposure.

Each UTC day, at the last bar close, the target weight is
min(max_position_fraction, target_volatility / trailing annualized volatility).
The order executes at the next bar open, and only if the target quantity differs
from the current one by more than rebalance_band. Direction is never predicted.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_FLOOR, localcontext

from .domain import Candle

SECONDS_PER_YEAR = 365 * 86400
KEYS = {'strategy', 'symbol', 'timeframe_seconds', 'initial_cash', 'fee_bps', 'slippage_bps', 'quantity_step',
        'max_position_fraction', 'vol_window', 'target_volatility', 'rebalance_band'}


@dataclass(frozen=True)
class VolTargetConfig:
    strategy: str
    symbol: str
    timeframe_seconds: int
    initial_cash: Decimal
    fee_bps: Decimal
    slippage_bps: Decimal
    quantity_step: Decimal
    max_position_fraction: Decimal
    vol_window: int
    target_volatility: Decimal
    rebalance_band: Decimal


def parse_vol_target(values: dict, decimal) -> VolTargetConfig:
    if set(values) != KEYS or values['strategy'] != 'vol_target':
        raise ValueError(f'vol_target config must contain exactly {sorted(KEYS)}')
    if not isinstance(values['symbol'], str) or not values['symbol'].strip():
        raise ValueError('symbol must be a nonempty string')
    if type(values['timeframe_seconds']) is not int or values['timeframe_seconds'] <= 0:
        raise ValueError('timeframe_seconds must be a positive integer')
    if 86400 % values['timeframe_seconds']:
        raise ValueError('timeframe_seconds must divide a day, so daily rebalances align to bar closes')
    if type(values['vol_window']) is not int or values['vol_window'] < 2:
        raise ValueError('vol_window must be an integer >= 2')
    numbers = {k: decimal(values[k]) for k in KEYS - {'strategy', 'symbol', 'timeframe_seconds', 'vol_window'}}
    cfg = VolTargetConfig(strategy='vol_target', symbol=values['symbol'],
                          timeframe_seconds=values['timeframe_seconds'], vol_window=values['vol_window'], **numbers)
    if cfg.initial_cash <= 0 or cfg.quantity_step <= 0 or cfg.target_volatility <= 0:
        raise ValueError('initial_cash, quantity_step and target_volatility must be positive')
    if any(not 0 <= v < 10000 for v in (cfg.fee_bps, cfg.slippage_bps)):
        raise ValueError('fee_bps and slippage_bps must be in [0, 10000)')
    if not 0 < cfg.max_position_fraction <= 1:
        raise ValueError('max_position_fraction must be in (0, 1]')
    if not 0 <= cfg.rebalance_band < 1:
        raise ValueError('rebalance_band must be in [0, 1)')
    return cfg


def warmup(cfg: VolTargetConfig) -> int:
    return cfg.vol_window + 1


def realized_volatility(closes: list[Decimal], window: int, bars_per_year: Decimal) -> Decimal:
    """Annualized sample standard deviation of the last `window` simple close-to-close returns."""
    recent = closes[-(window + 1):]
    returns = [b / a - 1 for a, b in zip(recent, recent[1:])]
    mean = sum(returns, Decimal(0)) / window
    variance = sum(((r - mean) ** 2 for r in returns), Decimal(0)) / (window - 1)
    return (variance * bars_per_year).sqrt()


def target_weight(volatility: Decimal, target: Decimal, cap: Decimal) -> Decimal:
    if volatility == 0:
        return cap
    return min(cap, target / volatility)


def _floor(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_FLOOR) * step


def simulate_vol_target(candles: list[Candle], cfg: VolTargetConfig, digest: str, *, history=()) -> dict:
    from .research import CONTEXT, config_to_dict

    if not candles:
        raise ValueError('at least one candle required')
    with localcontext(CONTEXT):
        zero = Decimal(0)
        fee, slip = cfg.fee_bps / 10000, cfg.slippage_bps / 10000
        bars_per_year = Decimal(SECONDS_PER_YEAR) / cfg.timeframe_seconds
        closes = [bar.close for bar in history[-warmup(cfg):]]
        cash, quantity, fees = cfg.initial_cash, zero, zero
        peak, drawdown, exposure = cash, zero, zero
        pending = None  # target weight decided at a daily close, executed at the next open
        fills, rejections, equity_curve = [], [], []
        for bar in candles:
            if pending is not None:
                equity = cash + quantity * bar.open
                # Size against cost-inclusive price so post-trade weight never exceeds the target.
                target = _floor(equity * pending / (bar.open * (1 + slip) * (1 + fee)), cfg.quantity_step)
                change = target - quantity
                if change and (not quantity or abs(change) > cfg.rebalance_band * quantity):
                    if change > 0:
                        price = bar.open * (1 + slip)
                        size = min(change, _floor(cash / (price * (1 + fee)), cfg.quantity_step))
                        commission = price * size * fee
                        if size <= 0:
                            rejections.append(dict(timestamp=bar.open_time.isoformat(), reason='INSUFFICIENT_CASH'))
                        elif price * size + commission > cash:
                            rejections.append(dict(timestamp=bar.open_time.isoformat(), reason='NUMERIC_LIMIT_EXCEEDED'))
                        else:
                            cash -= price * size + commission
                            quantity += size
                            fees += commission
                            fills.append(_fill('BUY', bar, price, size, commission, pending, cash, quantity))
                    else:
                        price = bar.open * (1 - slip)
                        size = -change
                        commission = price * size * fee
                        cash += price * size - commission
                        quantity -= size
                        fees += commission
                        fills.append(_fill('SELL', bar, price, size, commission, pending, cash, quantity))
            equity = cash + quantity * bar.close
            peak = max(peak, equity)
            drawdown = max(drawdown, (peak - equity) / peak)
            exposure += quantity * bar.close / equity
            equity_curve.append(dict(timestamp=bar.open_time.isoformat(), equity=str(equity)))
            closes.append(bar.close)
            pending = None
            closes_at = int(bar.open_time.timestamp()) + cfg.timeframe_seconds
            if closes_at % 86400 == 0 and len(closes) > cfg.vol_window:
                volatility = realized_volatility(closes, cfg.vol_window, bars_per_year)
                pending = target_weight(volatility, cfg.target_volatility, cfg.max_position_fraction)
        equity = cash + quantity * candles[-1].close
        return dict(schema_version=1, package_version='0.1.0', strategy='vol_target', symbol=cfg.symbol,
                    timeframe_seconds=cfg.timeframe_seconds, config=config_to_dict(cfg), data_sha256=digest,
                    start=candles[0].open_time.isoformat(), end=candles[-1].open_time.isoformat(),
                    fills=fills, trade_count=len(fills), closed_trades=[], risk_rejections=rejections,
                    cash=str(cash), quantity=str(quantity), fees=str(fees), final_equity=str(equity),
                    total_return=str(equity / cfg.initial_cash - 1), max_drawdown=str(drawdown),
                    average_exposure=str(exposure / len(candles)), equity_curve=equity_curve)


def _fill(side, bar, price, size, commission, weight, cash, quantity) -> dict:
    position_value = quantity * bar.open
    return dict(side=side, timestamp=bar.open_time.isoformat(), reference_price=str(bar.open), price=str(price),
                quantity=str(size), fee=str(commission), reason='REBALANCE', target_weight=str(weight),
                position_value=str(position_value), equity=str(cash + position_value))
