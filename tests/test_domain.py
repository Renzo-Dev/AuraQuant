from datetime import datetime
from decimal import Decimal

import pytest

from auraquant.domain import Candle, RunConfig


def test_accepts_valid_utc_candle(valid_candle: Candle) -> None:
    assert valid_candle.close == Decimal("102")


def test_rejects_naive_candle_time() -> None:
    with pytest.raises(ValueError, match="open_time"):
        Candle(
            open_time=datetime(2026, 1, 1),
            open=Decimal("100"),
            high=Decimal("105"),
            low=Decimal("95"),
            close=Decimal("102"),
            volume=Decimal("10"),
        )


def test_rejects_non_positive_candle_price(valid_time: datetime) -> None:
    with pytest.raises(ValueError, match="close"):
        Candle(
            open_time=valid_time,
            open=Decimal("100"),
            high=Decimal("105"),
            low=Decimal("95"),
            close=Decimal("0"),
            volume=Decimal("10"),
        )


def test_rejects_negative_volume(valid_time: datetime) -> None:
    with pytest.raises(ValueError, match="volume"):
        Candle(
            open_time=valid_time,
            open=Decimal("100"),
            high=Decimal("105"),
            low=Decimal("95"),
            close=Decimal("102"),
            volume=Decimal("-1"),
        )


def test_accepts_valid_run_config(valid_config: RunConfig) -> None:
    assert valid_config.fast_window == 20


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("fee_rate", Decimal("-0.1"), "fee_rate"),
        ("slippage_rate", Decimal("-0.1"), "slippage_rate"),
        ("allocation_fraction", Decimal("0"), "allocation_fraction"),
        ("allocation_fraction", Decimal("1.1"), "allocation_fraction"),
    ],
)
def test_rejects_invalid_cost_or_allocation(field: str, value: Decimal, message: str) -> None:
    values = {
        "initial_cash": Decimal("10000"),
        "fee_rate": Decimal("0.001"),
        "slippage_rate": Decimal("0.0005"),
        "fast_window": 20,
        "slow_window": 50,
        "allocation_fraction": Decimal("0.95"),
    }
    values[field] = value
    with pytest.raises(ValueError, match=message):
        RunConfig(**values)


def test_rejects_non_positive_initial_cash(valid_config: RunConfig) -> None:
    with pytest.raises(ValueError, match="initial_cash"):
        RunConfig(
            initial_cash=Decimal("0"),
            fee_rate=valid_config.fee_rate,
            slippage_rate=valid_config.slippage_rate,
            fast_window=valid_config.fast_window,
            slow_window=valid_config.slow_window,
            allocation_fraction=valid_config.allocation_fraction,
        )


def test_rejects_fast_window_not_less_than_slow(valid_config: RunConfig) -> None:
    with pytest.raises(ValueError, match="fast_window"):
        RunConfig(
            initial_cash=valid_config.initial_cash,
            fee_rate=valid_config.fee_rate,
            slippage_rate=valid_config.slippage_rate,
            fast_window=50,
            slow_window=20,
            allocation_fraction=valid_config.allocation_fraction,
        )


def test_rejects_inconsistent_ohlc_range(valid_time: datetime) -> None:
    with pytest.raises(ValueError, match="high"):
        Candle(
            open_time=valid_time,
            open=Decimal("100"),
            high=Decimal("99"),
            low=Decimal("95"),
            close=Decimal("102"),
            volume=Decimal("10"),
        )


def test_rejects_non_finite_candle_values(valid_time: datetime) -> None:
    with pytest.raises(ValueError, match="open"):
        Candle(
            open_time=valid_time,
            open=Decimal("NaN"),
            high=Decimal("105"),
            low=Decimal("95"),
            close=Decimal("102"),
            volume=Decimal("10"),
        )


def test_rejects_non_finite_run_config(valid_config: RunConfig) -> None:
    with pytest.raises(ValueError, match="fee_rate"):
        RunConfig(
            initial_cash=valid_config.initial_cash,
            fee_rate=Decimal("Infinity"),
            slippage_rate=valid_config.slippage_rate,
            fast_window=valid_config.fast_window,
            slow_window=valid_config.slow_window,
            allocation_fraction=valid_config.allocation_fraction,
        )
