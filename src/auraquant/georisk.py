"""28-day trend on the perpetual, traded only when world risk agrees with its direction.

Design: docs/superpowers/specs/2026-12-23-news-confirmed-trend-design.md. The account model is that of
tsmom; it is repeated here because tsmom.py is frozen while its shadow record runs.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, fields
from datetime import timedelta
from decimal import Decimal, ROUND_FLOOR, localcontext

from .carry import CarryBar
from .riskindex import VARIANTS, RiskIndex
from .tsmom import KEYS as TREND_KEYS, MomentumConfig, parse_momentum, warmup
from .vol_target import SECONDS_PER_YEAR, realized_volatility, target_weight

KEYS = TREND_KEYS | {'risk_variant', 'risk_sha256'}


@dataclass(frozen=True)
class GeoRiskConfig(MomentumConfig):
    risk_variant: str
    risk_sha256: str


@dataclass(frozen=True)
class RiskBar(CarryBar):
    risk: float | None = None  # score known at this bar's close, set on UTC day closes only


def parse_georisk(values: dict, decimal) -> GeoRiskConfig:
    if set(values) != KEYS:
        raise ValueError(f'georisk config must contain exactly {sorted(KEYS)}')
    if values['risk_variant'] not in VARIANTS or not isinstance(values['risk_sha256'], str):
        raise ValueError('unknown risk_variant or invalid risk_sha256')
    base = parse_momentum({k: values[k] for k in TREND_KEYS}, decimal)
    return GeoRiskConfig(**{f.name: getattr(base, f.name) for f in fields(base)},
                         risk_variant=values['risk_variant'], risk_sha256=values['risk_sha256'])


def _closes_day(bar, seconds: int) -> bool:
    return (int(bar.open_time.timestamp()) + seconds) % 86400 == 0


def attach_risk(bars: list[CarryBar], index: RiskIndex, seconds: int) -> list[RiskBar]:
    names = [f.name for f in fields(CarryBar)]
    return [RiskBar(*(getattr(b, n) for n in names),
                    index.score((b.open_time + timedelta(seconds=seconds)).date()) if _closes_day(b, seconds) else None)
            for b in bars]


def agreed(trend: int, score: float) -> int:
    """+1 long, -1 short, 0 when price and world risk disagree."""
    return trend if (trend > 0 and score < 0.5) or (trend < 0 and score > 0.5) else 0


def _trend(closes, lookback: int) -> int:
    move = closes[-1] - closes[-1 - lookback]
    return (move > 0) - (move < 0)


def simulate_georisk(bars: list[RiskBar], cfg: GeoRiskConfig, digest: str, *, history=(), decisions=None) -> dict:
    from .research import CONTEXT, config_to_dict

    if not bars or not isinstance(bars[0], RiskBar):
        raise ValueError('georisk needs bars joined with a risk series: use `research run --risk`')
    with localcontext(CONTEXT):
        zero = Decimal(0)
        fee, slip = cfg.fee_bps / 10000, cfg.slippage_bps / 10000
        per_year = Decimal(SECONDS_PER_YEAR) / cfg.timeframe_seconds
        closes = [b.fut_close for b in history[-warmup(cfg):]]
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
            if _closes_day(bar, cfg.timeframe_seconds) and len(closes) >= warmup(cfg):
                trend = _trend(closes, cfg.lookback)
                pending = agreed(trend, bar.risk) * target_weight(
                    realized_volatility(closes, cfg.vol_window, per_year), cfg.target_volatility,
                    cfg.max_position_fraction)
                if decisions is not None:
                    decisions.append(dict(time=bar.open_time + timedelta(seconds=cfg.timeframe_seconds), trend=trend,
                                          risk=bar.risk, weight=pending, price=bar.fut_close))
        return dict(schema_version=1, package_version='0.1.0', strategy='georisk', symbol=cfg.symbol,
                    timeframe_seconds=cfg.timeframe_seconds, config=config_to_dict(cfg), data_sha256=digest,
                    start=bars[0].open_time.isoformat(), end=bars[-1].open_time.isoformat(), fills=fills,
                    trade_count=len(fills), closed_trades=[], risk_rejections=[], cash=str(cash),
                    quantity=str(quantity), fees=str(fees), funding_income=str(funding), final_equity=str(equity),
                    total_return=str(equity / cfg.initial_cash - 1), max_drawdown=str(drawdown),
                    average_exposure=str(exposure / len(bars)), equity_curve=curve)


# Luck check --------------------------------------------------------------------


def _fold_days(bars, cfg, start: int, end: int) -> tuple[list[tuple], float]:
    """Everything a float replay needs per bar: open, funding cash per unit, and the day-close decision."""
    per_year = Decimal(SECONDS_PER_YEAR) / cfg.timeframe_seconds
    steps, need = [], warmup(cfg)
    for i in range(start, end):
        bar, decision = bars[i], None
        if _closes_day(bar, cfg.timeframe_seconds):
            closes = [b.fut_close for b in bars[i + 1 - need:i + 1]]
            with localcontext() as context:
                context.prec = 28
                weight = target_weight(realized_volatility(closes, cfg.vol_window, per_year), cfg.target_volatility,
                                       cfg.max_position_fraction)
            decision = _trend(closes, cfg.lookback), float(weight), (bar.open_time.date() - bars[0].open_time.date()).days
        owed = 0.0 if bar.funding is None else float((bar.mark_open or bar.fut_open) * bar.funding)
        if owed or decision or not steps or steps[-1][2]:
            steps.append((float(bar.fut_open), owed, decision))
    return steps, float(bars[end - 1].fut_close)


def _replay(steps, last_close: float, cfg, scores) -> float:
    fee, slip, band, unit = (float(v) for v in (cfg.fee_bps / 10000, cfg.slippage_bps / 10000, cfg.rebalance_band,
                                                cfg.quantity_step))
    cash = start = float(cfg.initial_cash)
    quantity, pending = 0.0, None
    for price, owed, decision in steps:
        cash -= quantity * owed
        if pending is not None:
            size = (cash + quantity * price) * abs(pending) / (price * (1 + slip + fee))
            target = math.copysign(math.floor(size / unit) * unit, pending)
            change = target - quantity
            if change and (quantity * target <= 0 or abs(change) > band * abs(quantity)):
                paid = price * (1 + slip if change > 0 else 1 - slip)
                cash -= paid * change + paid * abs(change) * fee
                quantity = target
        pending = None if decision is None else agreed(decision[0], scores[decision[2]]) * decision[1]
    return (cash + quantity * last_close) / start - 1


def luck_check(bars: list[RiskBar], cfg: GeoRiskConfig, folds: int = 5, margin: int = 30) -> dict:
    """Mean fold return with the real risk series against every circular day shift of it."""
    size, remainder = divmod(len(bars) - warmup(cfg), folds)
    start, prepared = warmup(cfg), []
    for index in range(folds):
        end = start + size + (index < remainder)
        prepared.append(_fold_days(bars, cfg, start, end))
        start = end
    scores = [b.risk for b in bars if b.risk is not None]

    def mean(series) -> float:
        return sum(_replay(steps, last, cfg, series) for steps, last in prepared) / folds

    real = mean(scores)
    shifted = [mean(scores[k:] + scores[:k]) for k in range(margin, len(scores) - margin + 1)]
    return dict(real=real, shifts=len(shifted), beaten=sum(real > s for s in shifted) / len(shifted),
                median_shifted=sorted(shifted)[len(shifted) // 2])
