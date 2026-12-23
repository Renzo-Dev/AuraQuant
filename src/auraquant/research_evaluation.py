"""Fixed-parameter chronological evaluation, not a sealed holdout study."""

from decimal import Decimal, ROUND_FLOOR, localcontext
from statistics import median

from .domain import Candle
from .research import CONTEXT, Config, config_to_dict
from .research_engine import simulate


def benchmark(candles: list[Candle], config: Config, allocation: Decimal = Decimal(1)) -> dict:
    """Buy once at the first open with `allocation` of capital; mark without hypothetical exit fees.

    allocation=1 is fully invested. allocation=max_position_fraction matches the strategy's
    exposure cap, an upper bound on its exposure, not its realized time in market.
    """
    if not candles:
        raise ValueError('benchmark requires candles')
    if not Decimal(0) < allocation <= 1:
        raise ValueError('benchmark allocation must be in (0, 1]')
    with localcontext(CONTEXT):
        cash = config.initial_cash
        price = candles[0].open * (1 + config.slippage_bps / 10000)
        fee_rate = config.fee_bps / 10000
        raw = cash * allocation / (price * (1 + fee_rate))
        quantity = (raw / config.quantity_step).to_integral_value(rounding=ROUND_FLOOR) * config.quantity_step
        fee = price * quantity * fee_rate
        cost = price * quantity + fee
        rejection = None
        if not quantity:
            rejection = 'BELOW_QUANTITY_STEP'
        elif cost > cash * allocation:
            rejection = 'NUMERIC_LIMIT_EXCEEDED'
        if rejection:
            quantity, fee, cost = Decimal(0), Decimal(0), Decimal(0)
        cash -= cost
        peak = config.initial_cash
        drawdown = Decimal(0)
        curve = []
        for bar in candles:
            equity = cash + quantity * bar.close
            peak = max(peak, equity)
            drawdown = max(drawdown, (peak - equity) / peak)
            curve.append(dict(timestamp=bar.open_time.isoformat(), equity=str(equity)))
        policy = 'fully_invested_buy_and_hold' if allocation == 1 else 'exposure_capped_buy_and_hold'
        return dict(policy=policy, allocation_fraction=str(allocation), cash=str(cash), quantity=str(quantity),
                    entry_price=str(price), fees=str(fee), rejection=rejection,
                    final_equity=str(equity), total_return=str(equity / config.initial_cash - 1),
                    max_drawdown=str(drawdown), equity_curve=curve)


def run_walk_forward(candles: list[Candle], config: Config, digest: str, folds: int = 5) -> dict:
    if type(folds) is not int or folds < 2:
        raise ValueError('folds must be an integer >= 2')
    from .vol_target import VolTargetConfig, warmup as vol_warmup

    from .carry import CarryConfig, warmup as carry_warmup

    from .georisk import GeoRiskConfig, simulate_georisk
    from .tsmom import MomentumConfig, warmup as momentum_warmup

    if isinstance(config, MomentumConfig):
        warmup = momentum_warmup(config)
    elif isinstance(config, VolTargetConfig):
        warmup = vol_warmup(config)
    elif isinstance(config, CarryConfig):
        warmup = carry_warmup(config)
    else:
        warmup = max(config.slow_window, config.trend_filter_window or 0)
    if len(candles) < warmup + 2 * folds:
        raise ValueError('insufficient history: require strategy warmup + 2 * folds candles')
    with localcontext(CONTEXT):
        size, remainder = divmod(len(candles) - warmup, folds)
        start = warmup
        windows = []
        for index in range(folds):
            end = start + size + (index < remainder)
            test = candles[start:end]
            history = candles[start-warmup:start]
            run = simulate_georisk if isinstance(config, GeoRiskConfig) else simulate
            strategy = run(test, config, digest, history=history)
            windows.append(dict(index=index + 1, warmup_start=history[0].open_time.isoformat(),
                                warmup_end=history[-1].open_time.isoformat(), test_start=test[0].open_time.isoformat(),
                                test_end=test[-1].open_time.isoformat(), test_count=len(test),
                                strategy=strategy, benchmark=benchmark(test, config),
                                capped_benchmark=benchmark(test, config, config.max_position_fraction)))
            start = end
        returns = [Decimal(w['strategy']['total_return']) for w in windows]
        return dict(report_type='strict_walk_forward', schema_version=2, package_version='0.1.0',
                    data_sha256=digest, data_hash_scope='full_input_csv',
                    config=config_to_dict(config),
                    limitations=['Fixed parameters; no optimization or protected holdout.',
                                 'Independent capital resets; fold returns must not be compounded.',
                                 'Fully invested passive benchmark is not risk matched.',
                                 'Capped benchmark matches the maximum position fraction, not realized exposure.'],
                    folds=windows, summary=dict(count=folds, weighting='equal_per_fold',
                    mean_return=str(sum(returns, Decimal(0)) / folds), median_return=str(median(returns)),
                    worst_return=str(min(returns)), positive_folds=sum(r > 0 for r in returns),
                    beating_benchmark_folds=_beating(windows, 'benchmark'),
                    beating_capped_benchmark_folds=_beating(windows, 'capped_benchmark')))


def _beating(windows: list[dict], key: str) -> int:
    return sum(Decimal(w['strategy']['total_return']) > Decimal(w[key]['total_return']) for w in windows)


def drawdown_matched_benchmark(candles: list[Candle], config: Config, target_drawdown: Decimal,
                               iterations: int = 40) -> dict:
    """Largest buy-and-hold allocation whose max drawdown does not exceed the target.

    Drawdown is nondecreasing in allocation, so a fixed-length bisection is deterministic.
    Allocation 0 (cash) is returned when even a tiny position exceeds the target.
    """
    with localcontext(CONTEXT):
        full = benchmark(candles, config)
        if Decimal(full['max_drawdown']) <= target_drawdown:
            best, allocation = full, Decimal(1)
        else:
            low, high, best, allocation = Decimal(0), Decimal(1), None, Decimal(0)
            for _ in range(iterations):
                middle = (low + high) / 2
                trial = benchmark(candles, config, middle)
                if Decimal(trial['max_drawdown']) <= target_drawdown:
                    low, best, allocation = middle, trial, middle
                else:
                    high = middle
        if best is None or not Decimal(best['quantity']):
            # A rounded-to-zero position is cash, whatever allocation produced it.
            return dict(policy='drawdown_matched_buy_and_hold', allocation_fraction='0', quantity='0',
                        total_return='0', max_drawdown='0', target_drawdown=str(target_drawdown))
        return dict(policy='drawdown_matched_buy_and_hold', allocation_fraction=str(allocation),
                    quantity=best['quantity'], total_return=best['total_return'], max_drawdown=best['max_drawdown'],
                    target_drawdown=str(target_drawdown))


REBALANCED_BAND = Decimal('0.2')


def rebalanced_matched_benchmark(candles: list[Candle], config, target_drawdown: Decimal, *, history=(),
                                 iterations: int = 40) -> dict:
    """Largest constant weight, rebalanced daily with a 20% band, whose max drawdown stays within the target.

    Uses the volatility-target simulator with an unreachable volatility target, so the weight
    always equals its cap. Fees, slippage, quantity step and cash come from the strategy config.
    """
    from .vol_target import VolTargetConfig, simulate_vol_target

    def run(weight: Decimal) -> dict:
        control = VolTargetConfig(strategy='vol_target', symbol=config.symbol,
                                  timeframe_seconds=config.timeframe_seconds, initial_cash=config.initial_cash,
                                  fee_bps=config.fee_bps, slippage_bps=config.slippage_bps,
                                  quantity_step=config.quantity_step, max_position_fraction=weight, vol_window=2,
                                  target_volatility=Decimal('1e12'), rebalance_band=REBALANCED_BAND)
        return simulate_vol_target(candles, control, 'benchmark', history=list(history)[-3:])

    with localcontext(CONTEXT):
        full = run(Decimal(1))
        if Decimal(full['max_drawdown']) <= target_drawdown:
            best, weight = full, Decimal(1)
        else:
            low, high, best, weight = Decimal(0), Decimal(1), None, Decimal(0)
            for _ in range(iterations):
                middle = (low + high) / 2
                trial = run(middle)
                if Decimal(trial['max_drawdown']) <= target_drawdown:
                    low, best, weight = middle, trial, middle
                else:
                    high = middle
        if best is None or not best['fills']:
            return dict(policy='drawdown_matched_constant_weight_rebalanced', weight='0', total_return='0',
                        max_drawdown='0', target_drawdown=str(target_drawdown), rebalances=0)
        return dict(policy='drawdown_matched_constant_weight_rebalanced', weight=str(weight),
                    total_return=best['total_return'], max_drawdown=best['max_drawdown'],
                    target_drawdown=str(target_drawdown), rebalances=best['trade_count'])
