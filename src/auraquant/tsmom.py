"""Time-series momentum on the USDT-M perpetual: long after a rise, short after a fall.

At each UTC day close the sign of the trailing `lookback`-bar return sets the direction and
volatility targeting sets the size. Orders fill at the next open. Funding is paid by longs to
shorts. Liquidation is not modeled: the weight cap is at most 0.5, and equity <= 0 fails.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal, ROUND_FLOOR, localcontext

from .carry import CarryBar
from .vol_target import SECONDS_PER_YEAR, realized_volatility, target_weight

KEYS = {'strategy', 'symbol', 'timeframe_seconds', 'initial_cash', 'fee_bps', 'slippage_bps', 'quantity_step',
        'max_position_fraction', 'lookback', 'vol_window', 'target_volatility', 'rebalance_band'}
_INTEGERS = ('timeframe_seconds', 'lookback', 'vol_window')


@dataclass(frozen=True)
class MomentumConfig:
    strategy: str
    symbol: str
    timeframe_seconds: int
    initial_cash: Decimal
    fee_bps: Decimal
    slippage_bps: Decimal
    quantity_step: Decimal
    max_position_fraction: Decimal
    lookback: int
    vol_window: int
    target_volatility: Decimal
    rebalance_band: Decimal


def parse_momentum(values: dict, decimal) -> MomentumConfig:
    if set(values) != KEYS:
        raise ValueError(f'tsmom config must contain exactly {sorted(KEYS)}')
    if not isinstance(values['symbol'], str) or not values['symbol'].strip():
        raise ValueError('symbol must be a nonempty string')
    if any(type(values[k]) is not int or values[k] < 2 for k in _INTEGERS):
        raise ValueError('timeframe_seconds, lookback and vol_window must be integers >= 2')
    if 86400 % values['timeframe_seconds']:
        raise ValueError('timeframe_seconds must divide a day')
    cfg = MomentumConfig(**{k: values[k] if k in _INTEGERS or k in ('strategy', 'symbol') else decimal(values[k])
                            for k in KEYS})
    if cfg.initial_cash <= 0 or cfg.quantity_step <= 0 or cfg.target_volatility <= 0:
        raise ValueError('initial_cash, quantity_step and target_volatility must be positive')
    if any(not 0 <= v < 10000 for v in (cfg.fee_bps, cfg.slippage_bps)):
        raise ValueError('fee_bps and slippage_bps must be in [0, 10000)')
    if not 0 < cfg.max_position_fraction <= Decimal('0.5'):
        raise ValueError('max_position_fraction must be in (0, 0.5]')
    if not 0 <= cfg.rebalance_band < 1:
        raise ValueError('rebalance_band must be in [0, 1)')
    return cfg


def warmup(cfg: MomentumConfig) -> int:
    return max(cfg.lookback, cfg.vol_window) + 1


def simulate_momentum(bars: list[CarryBar], cfg: MomentumConfig, digest: str, *, history=(), decisions=None) -> dict:
    from .research import CONTEXT, config_to_dict

    if not bars or not isinstance(bars[0], CarryBar):
        raise ValueError('tsmom needs joined spot, futures and funding data: use `research run`')
    with localcontext(CONTEXT):
        zero = Decimal(0)
        fee, slip = cfg.fee_bps / 10000, cfg.slippage_bps / 10000
        bars_per_year = Decimal(SECONDS_PER_YEAR) / cfg.timeframe_seconds
        closes = [b.fut_close for b in history[-warmup(cfg):]]
        # Linear perpetual as a signed position: equity is cash + quantity * price.
        cash, quantity, fees, funding = cfg.initial_cash, zero, zero, zero
        peak, drawdown, exposure = cash, zero, zero
        pending, fills, curve = None, [], []
        for bar in bars:
            if bar.funding is not None and quantity:
                payment = -quantity * (bar.fut_open if bar.mark_open is None else bar.mark_open) * bar.funding
                cash += payment
                funding += payment
            if pending is not None:
                equity = cash + quantity * bar.fut_open
                size = equity * abs(pending) / (bar.fut_open * (1 + slip + fee))
                size = (size / cfg.quantity_step).to_integral_value(rounding=ROUND_FLOOR) * cfg.quantity_step
                target = size.copy_sign(pending)
                change = target - quantity
                if change and (quantity * target <= 0 or abs(change) > cfg.rebalance_band * abs(quantity)):
                    price = bar.fut_open * (1 + slip if change > 0 else 1 - slip)
                    commission = price * abs(change) * fee
                    cash -= price * change + commission
                    quantity = target
                    fees += commission
                    fills.append(dict(side='BUY' if change > 0 else 'SELL', timestamp=bar.open_time.isoformat(),
                                      price=str(price), quantity=str(abs(change)), fee=str(commission),
                                      reason='REBALANCE', target_weight=str(pending)))
            equity = cash + quantity * bar.fut_close
            if equity <= 0:
                raise ValueError('equity exhausted: liquidation is not modeled')
            peak = max(peak, equity)
            drawdown = max(drawdown, (peak - equity) / peak)
            exposure += quantity * bar.fut_close / equity
            curve.append(dict(timestamp=bar.open_time.isoformat(), equity=str(equity)))
            closes.append(bar.fut_close)
            pending = None
            closed = int(bar.open_time.timestamp()) + cfg.timeframe_seconds
            if closed % 86400 == 0 and len(closes) >= warmup(cfg):
                weight = target_weight(realized_volatility(closes, cfg.vol_window, bars_per_year),
                                       cfg.target_volatility, cfg.max_position_fraction)
                move = closes[-1] - closes[-1 - cfg.lookback]
                pending = weight if move > 0 else -weight if move < 0 else zero
                if decisions is not None:
                    action = 'LONG' if pending > 0 else 'SHORT' if pending < 0 else 'FLAT'
                    decisions.append((bar.open_time + timedelta(seconds=cfg.timeframe_seconds), action))
        return dict(schema_version=1, package_version='0.1.0', strategy='tsmom', symbol=cfg.symbol,
                    timeframe_seconds=cfg.timeframe_seconds, config=config_to_dict(cfg), data_sha256=digest,
                    start=bars[0].open_time.isoformat(), end=bars[-1].open_time.isoformat(), fills=fills,
                    trade_count=len(fills), closed_trades=[], risk_rejections=[], cash=str(cash),
                    quantity=str(quantity), fees=str(fees), funding_income=str(funding), final_equity=str(equity),
                    total_return=str(equity / cfg.initial_cash - 1), max_drawdown=str(drawdown),
                    average_exposure=str(exposure / len(bars)), equity_curve=curve)
