"""Cash-and-carry: long spot BTC, short an equal quantity of the USDT-M perpetual, earn funding.

Order of events in each bar:
1. at the open, funding is settled on the short held into that moment (positive rate: short receives);
2. orders decided at an earlier close execute at the open, each leg at its own price;
3. the short is liquidated if the mark price high (trade price high in epochs without mark data)
   reaches the liquidation price; the whole
   remaining margin is lost (conservative), and the unhedged spot is sold at the next open;
4. equity is marked at the close;
5. at the last close of each UTC day the next action is decided.
Design: docs/superpowers/specs/2026-12-21-funding-carry-design.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal, ROUND_FLOOR, localcontext

from .domain import Candle

FUNDING_SECONDS = 8 * 3600
KEYS = {'strategy', 'symbol', 'timeframe_seconds', 'initial_cash', 'spot_fee_bps', 'futures_fee_bps',
        'slippage_bps', 'quantity_step', 'margin_fraction', 'maintenance_margin_rate', 'rebalance_band',
        'funding_window', 'funding_threshold'}


@dataclass(frozen=True)
class CarryBar:
    """Spot fields keep Candle names, so benchmarks and fold logic work unchanged."""
    open_time: object
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    fut_open: Decimal
    fut_high: Decimal
    fut_low: Decimal
    fut_close: Decimal
    funding: Decimal | None  # rate settled at open_time, if a payment falls there
    mark_open: Decimal | None = None  # Binance mark price; None in epochs that sealed none
    mark_high: Decimal | None = None


@dataclass(frozen=True)
class CarryConfig:
    strategy: str
    symbol: str
    timeframe_seconds: int
    initial_cash: Decimal
    spot_fee_bps: Decimal
    futures_fee_bps: Decimal
    slippage_bps: Decimal
    quantity_step: Decimal
    margin_fraction: Decimal
    maintenance_margin_rate: Decimal
    rebalance_band: Decimal
    funding_window: int
    funding_threshold: Decimal

    # Benchmarks buy spot: they use spot fees and the spot share of capital.
    @property
    def fee_bps(self) -> Decimal:
        return self.spot_fee_bps

    @property
    def max_position_fraction(self) -> Decimal:
        return 1 - self.margin_fraction


def parse_carry(values: dict, decimal) -> CarryConfig:
    if set(values) != KEYS:
        raise ValueError(f'carry config must contain exactly {sorted(KEYS)}')
    if not isinstance(values['symbol'], str) or not values['symbol'].strip():
        raise ValueError('symbol must be a nonempty string')
    tf = values['timeframe_seconds']
    if type(tf) is not int or tf <= 0 or FUNDING_SECONDS % tf or 86400 % tf:
        raise ValueError('timeframe_seconds must divide 8 hours')
    if type(values['funding_window']) is not int or values['funding_window'] < 0:
        raise ValueError('funding_window must be a nonnegative integer')
    numbers = {k: decimal(values[k]) for k in KEYS - {'strategy', 'symbol', 'timeframe_seconds', 'funding_window'}}
    cfg = CarryConfig(strategy='carry', symbol=values['symbol'], timeframe_seconds=tf,
                      funding_window=values['funding_window'], **numbers)
    if cfg.initial_cash <= 0 or cfg.quantity_step <= 0:
        raise ValueError('initial_cash and quantity_step must be positive')
    if any(not 0 <= v < 10000 for v in (cfg.spot_fee_bps, cfg.futures_fee_bps, cfg.slippage_bps)):
        raise ValueError('fees and slippage must be in [0, 10000) bps')
    if not 0 < cfg.margin_fraction < 1:
        raise ValueError('margin_fraction must be in (0, 1)')
    if not 0 < cfg.maintenance_margin_rate < Decimal('0.1'):
        raise ValueError('maintenance_margin_rate must be in (0, 0.1)')
    if not 0 < cfg.rebalance_band < 1:
        raise ValueError('rebalance_band must be in (0, 1)')
    return cfg


def warmup(cfg: CarryConfig) -> int:
    return max(1, cfg.funding_window * FUNDING_SECONDS // cfg.timeframe_seconds + 1)


def build_bars(spot: list[Candle], futures: list[Candle], funding, timeframe_seconds: int, *, mark=None) -> list[CarryBar]:
    """Join legs bar by bar; every 8h boundary inside the range must carry exactly one payment."""
    if len(spot) != len(futures) or any(s.open_time != f.open_time for s, f in zip(spot, futures)):
        raise ValueError('spot and futures candles must align bar by bar')
    if mark is not None and [m.open_time for m in mark] != [s.open_time for s in spot]:
        raise ValueError('mark price candles must align with spot bar by bar')
    rates = dict(funding)
    if len(rates) != len(funding):
        raise ValueError('duplicate funding timestamps')
    end = spot[-1].open_time + timedelta(seconds=timeframe_seconds)
    inside = {t for t in rates if spot[0].open_time <= t < end}
    boundaries = {s.open_time for s in spot if int(s.open_time.timestamp()) % FUNDING_SECONDS == 0}
    if inside != boundaries:
        raise ValueError('funding payments must match every 8h bar open in the range')
    return [CarryBar(s.open_time, s.open, s.high, s.low, s.close, s.volume, f.open, f.high, f.low, f.close,
                     rates.get(s.open_time), None if m is None else m.open, None if m is None else m.high)
            for s, f, m in zip(spot, futures, mark or [None] * len(spot))]


def _floor(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_FLOOR) * step


def simulate_carry(bars: list[CarryBar], cfg: CarryConfig, digest: str, *, history=(), decisions=None) -> dict:
    from .research import CONTEXT, config_to_dict

    if not bars:
        raise ValueError('at least one bar required')
    if not isinstance(bars[0], CarryBar):
        raise ValueError('carry needs joined spot, futures and funding data: use `research run`')
    with localcontext(CONTEXT):
        zero = Decimal(0)
        fs, ff, slip = cfg.spot_fee_bps / 10000, cfg.futures_fee_bps / 10000, cfg.slippage_bps / 10000
        m, mmr = cfg.margin_fraction, cfg.maintenance_margin_rate
        target_ratio = m / (1 - m)
        rates = [b.funding for b in history if b.funding is not None]
        state = dict(cash=cfg.initial_cash, spot=zero, short=zero, entry=zero, margin=zero)
        totals = dict(fees=zero, funding=zero)
        counts = dict(liquidations=0, rebalances=0, bars_in_market=0)
        fills, rejections, curve = [], [], []
        peak, drawdown, exposure = cfg.initial_cash, zero, zero
        pending = None

        def fill(side, leg, bar, price, quantity, fee, reason):
            fills.append(dict(side=side, leg=leg, timestamp=bar.open_time.isoformat(), price=str(price),
                              quantity=str(quantity), fee=str(fee), reason=reason))

        def enter(bar, reason):
            equity = state['cash']
            spot_price = bar.open * (1 + slip)
            fut_price = bar.fut_open * (1 - slip)
            quantity = _floor((1 - m) * equity / (spot_price * (1 + fs)), cfg.quantity_step)
            spot_cost = spot_price * quantity * (1 + fs)
            fut_fee = fut_price * quantity * ff
            if quantity <= 0 or spot_cost + fut_fee >= equity:
                rejections.append(dict(timestamp=bar.open_time.isoformat(), reason='INSUFFICIENT_CAPITAL'))
                return
            state.update(cash=zero, spot=quantity, short=quantity, entry=fut_price,
                         margin=equity - spot_cost - fut_fee)
            totals['fees'] += spot_price * quantity * fs + fut_fee
            fill('BUY', 'spot', bar, spot_price, quantity, spot_price * quantity * fs, reason)
            fill('SELL', 'futures', bar, fut_price, quantity, fut_fee, reason)

        def exit_(bar, reason):
            if state['spot']:
                price = bar.open * (1 - slip)
                fee = price * state['spot'] * fs
                state['cash'] += price * state['spot'] - fee
                totals['fees'] += fee
                fill('SELL', 'spot', bar, price, state['spot'], fee, reason)
            if state['short']:
                price = bar.fut_open * (1 + slip)
                fee = price * state['short'] * ff
                state['margin'] += state['short'] * (state['entry'] - price) - fee
                totals['fees'] += fee
                fill('BUY', 'futures', bar, price, state['short'], fee, reason)
            state.update(cash=state['cash'] + state['margin'], spot=zero, short=zero, entry=zero, margin=zero)

        for bar in bars:
            if bar.funding is not None:
                if state['short']:
                    reference = bar.fut_open if bar.mark_open is None else bar.mark_open
                    payment = state['short'] * reference * bar.funding
                    state['margin'] += payment
                    totals['funding'] += payment
                rates.append(bar.funding)
            if pending == 'ENTER':
                enter(bar, 'ENTER')
            elif pending in ('EXIT', 'EXIT_UNHEDGED'):
                exit_(bar, pending)
            elif pending == 'REBALANCE':
                exit_(bar, 'REBALANCE')
                enter(bar, 'REBALANCE')
                counts['rebalances'] += 1
            if state['short']:
                liquidation = (state['margin'] + state['short'] * state['entry']) / (state['short'] * (1 + mmr))
                # Binance liquidates on the mark price; trade prices are the fallback without it.
                high = bar.fut_high if bar.mark_high is None else bar.mark_high
                if high >= liquidation:
                    price = max(bar.fut_open if bar.mark_open is None else bar.mark_open, liquidation)
                    fill('BUY', 'futures', bar, price, state['short'], zero, 'LIQUIDATION')
                    state.update(short=zero, entry=zero, margin=zero)
                    counts['liquidations'] += 1
            unrealized = state['short'] * (state['entry'] - bar.fut_close)
            equity = state['cash'] + state['spot'] * bar.close + state['margin'] + unrealized
            peak = max(peak, equity)
            drawdown = max(drawdown, (peak - equity) / peak)
            exposure += (state['spot'] * bar.close - state['short'] * bar.fut_close) / equity
            counts['bars_in_market'] += bool(state['spot'] or state['short'])
            curve.append(dict(timestamp=bar.open_time.isoformat(), equity=str(equity)))
            pending = None
            if state['spot'] and not state['short']:
                pending = 'EXIT_UNHEDGED'
            elif (int(bar.open_time.timestamp()) + cfg.timeframe_seconds) % 86400 == 0:
                want = True
                if cfg.funding_window:
                    recent = rates[-cfg.funding_window:]
                    want = (len(recent) == cfg.funding_window
                            and sum(recent, zero) / cfg.funding_window > cfg.funding_threshold)
                holding = bool(state['short'])
                if want and not holding:
                    pending = 'ENTER'
                elif holding and not want:
                    pending = 'EXIT'
                elif holding:
                    ratio = (state['margin'] + unrealized) / (state['short'] * bar.fut_close)
                    if not target_ratio * (1 - cfg.rebalance_band) <= ratio <= target_ratio * (1 + cfg.rebalance_band):
                        pending = 'REBALANCE'
            if decisions is not None:
                closed = bar.open_time + timedelta(seconds=cfg.timeframe_seconds)
                if pending or int(closed.timestamp()) % 86400 == 0:
                    decisions.append((closed, pending or ('HOLD' if state['short'] else 'STAY_OUT')))
        last = bars[-1]
        equity = (state['cash'] + state['spot'] * last.close + state['margin']
                  + state['short'] * (state['entry'] - last.fut_close))
        return dict(schema_version=1, package_version='0.1.0', strategy='carry', symbol=cfg.symbol,
                    timeframe_seconds=cfg.timeframe_seconds, config=config_to_dict(cfg), data_sha256=digest,
                    start=bars[0].open_time.isoformat(), end=last.open_time.isoformat(), fills=fills,
                    trade_count=len(fills), closed_trades=[], risk_rejections=rejections, cash=str(state['cash']),
                    quantity=str(state['spot']), short_quantity=str(state['short']), margin=str(state['margin']),
                    fees=str(totals['fees']), funding_income=str(totals['funding']), final_equity=str(equity),
                    total_return=str(equity / cfg.initial_cash - 1), max_drawdown=str(drawdown),
                    average_exposure=str(exposure / len(bars)), time_in_market=str(Decimal(counts['bars_in_market']) / len(bars)),
                    liquidations=counts['liquidations'], rebalances=counts['rebalances'], equity_curve=curve)
