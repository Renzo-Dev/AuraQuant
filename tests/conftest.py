from datetime import datetime, timezone
from decimal import Decimal

import pytest

from auraquant.domain import Candle, RunConfig


@pytest.fixture
def valid_time() -> datetime:
    return datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def valid_candle(valid_time: datetime) -> Candle:
    return Candle(
        open_time=valid_time,
        open=Decimal("100"),
        high=Decimal("105"),
        low=Decimal("95"),
        close=Decimal("102"),
        volume=Decimal("10"),
    )


@pytest.fixture
def valid_config() -> RunConfig:
    return RunConfig(
        initial_cash=Decimal("10000"),
        fee_rate=Decimal("0.001"),
        slippage_rate=Decimal("0.0005"),
        fast_window=20,
        slow_window=50,
        allocation_fraction=Decimal("0.95"),
    )
