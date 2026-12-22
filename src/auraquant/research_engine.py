"""Causal spot simulation with fixed stops and fee-aware risk sizing."""

from decimal import Decimal, ROUND_FLOOR

from .domain import Candle
from .research import Config, config_to_dict


def simulate(candles: list[Candle], config: Config, digest: str, *, history=(), decisions=None) -> dict:
    from .vol_target import VolTargetConfig, simulate_vol_target

    if isinstance(config, VolTargetConfig):
        return simulate_vol_target(candles, config, digest, history=history)
    from .carry import CarryConfig, simulate_carry

    if isinstance(config, CarryConfig):
        return simulate_carry(candles, config, digest, history=history, decisions=decisions)
    from .tsmom import MomentumConfig, simulate_momentum

    if isinstance(config, MomentumConfig):
        return simulate_momentum(candles, config, digest, history=history, decisions=decisions)
    if not candles:
        raise ValueError('at least one candle required')
    zero = Decimal(0)
    cash = config.initial_cash
    quantity = zero
    stop = zero
    cost = zero
    realized = zero
    fees = zero
    peak = cash
    drawdown = zero
    pending = None
    previous = None
    trend = config.trend_filter_window
    closes = [bar.close for bar in history[-max(config.slow_window, trend or 0):]]
    if len(closes) >= config.slow_window:
        previous = (sum(closes[-config.fast_window:], zero) / config.fast_window,
                    sum(closes, zero) / config.slow_window)
    fills, trades, rejections, equity_curve = [], [], [], []
    fee = config.fee_bps / 10000
    slip = config.slippage_bps / 10000
    entry_fill = None

    def sell(bar, reference, reason):
        nonlocal cash, quantity, realized, fees, cost
        price = reference * (1 - slip)
        commission = price * quantity * fee
        proceeds = price * quantity - commission
        pnl = proceeds - cost
        fill = dict(side='SELL', timestamp=bar.open_time.isoformat(), reference_price=str(reference), price=str(price), quantity=str(quantity), fee=str(commission), reason=reason)
        fills.append(fill)
        trades.append(dict(entry=entry_fill, exit=fill, net_pnl=str(pnl)))
        cash += proceeds
        fees += commission
        realized += pnl
        quantity = zero
        cost = zero

    for bar in candles:
        stopped = False
        if quantity and bar.open <= stop:
            sell(bar, bar.open, 'GAP_STOP')
            stopped = True
        if pending == 'EXIT' and quantity:
            sell(bar, bar.open, 'CROSSOVER')
        elif pending == 'BUY' and not quantity and not stopped:
            price = bar.open * (1 + slip)
            stop = price * (1 - config.stop_fraction)
            stop_exit = stop * (1 - slip)
            unit_risk = price - stop_exit + price * fee + stop_exit * fee
            raw = min(cash * config.risk_fraction / unit_risk,
                      cash * config.max_position_fraction / price,
                      cash / (price * (1 + fee)))
            quantity = (raw / config.quantity_step).to_integral_value(rounding=ROUND_FLOOR) * config.quantity_step
            if quantity:
                commission = price * quantity * fee
                cost = price * quantity + commission
                if (cost > cash or price * quantity > cash * config.max_position_fraction
                        or quantity * unit_risk > cash * config.risk_fraction):
                    # Decimal division can round up before step flooring; fail closed.
                    rejections.append(dict(timestamp=bar.open_time.isoformat(), reason='NUMERIC_LIMIT_EXCEEDED'))
                    quantity = zero
                    cost = zero
                    pending = None
                else:
                    cash -= cost
                    fees += commission
                    entry_fill = dict(side='BUY', timestamp=bar.open_time.isoformat(), reference_price=str(bar.open), price=str(price), quantity=str(quantity), fee=str(commission), reason='CROSSOVER')
                    fills.append(entry_fill)
            else:
                rejections.append(dict(timestamp=bar.open_time.isoformat(), reason='BELOW_QUANTITY_STEP'))
        if quantity and bar.low <= stop:
            sell(bar, stop, 'STOP')
        equity = cash + quantity * bar.close
        peak = max(peak, equity)
        drawdown = max(drawdown, (peak - equity) / peak)
        equity_curve.append(dict(timestamp=bar.open_time.isoformat(), equity=str(equity)))
        closes.append(bar.close)
        pending = None
        if len(closes) >= config.slow_window:
            fast = sum(closes[-config.fast_window:], zero) / config.fast_window
            slow = sum(closes[-config.slow_window:], zero) / config.slow_window
            if previous is not None:
                if previous[0] <= previous[1] and fast > slow and _above_trend(closes, trend):
                    pending = 'BUY'
                elif previous[0] >= previous[1] and fast < slow:
                    pending = 'EXIT'
            previous = fast, slow
    equity = cash + quantity * candles[-1].close
    return dict(schema_version=1, package_version='0.1.0', symbol=config.symbol,
                timeframe_seconds=config.timeframe_seconds,
                config=config_to_dict(config),
                data_sha256=digest, start=candles[0].open_time.isoformat(), end=candles[-1].open_time.isoformat(),
                fills=fills, closed_trades=trades, trade_count=len(trades), risk_rejections=rejections,
                cash=str(cash), quantity=str(quantity), realized_pnl=str(realized),
                unrealized_pnl=str(quantity * candles[-1].close - cost), fees=str(fees),
                final_equity=str(equity), total_return=str(equity / config.initial_cash - 1),
                max_drawdown=str(drawdown), equity_curve=equity_curve)


def _above_trend(closes: list[Decimal], window: int | None) -> bool:
    """No filter passes; too little history for the average blocks entry (fail closed)."""
    if window is None:
        return True
    if len(closes) < window:
        return False
    return closes[-1] > sum(closes[-window:], Decimal(0)) / window
