from datetime import datetime, timedelta, timezone
from decimal import Decimal

from auraquant.domain import Candle
from auraquant.strategy import generate_signals, sma


def candles_from_closes(closes: list[str]) -> list[Candle]:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return [
        Candle(
            open_time=start + timedelta(hours=4 * index),
            open=Decimal(close),
            high=Decimal(close) + Decimal("1"),
            low=Decimal(close) - Decimal("1"),
            close=Decimal(close),
            volume=Decimal("10"),
        )
        for index, close in enumerate(closes)
    ]


def test_sma_is_none_until_window_is_complete() -> None:
    values = sma([Decimal("1"), Decimal("2"), Decimal("3")], 2)
    assert values == [None, Decimal("1.5"), Decimal("2.5")]


def test_upward_and_downward_crossings_emit_one_signal_each() -> None:
    candles = candles_from_closes(["10", "10", "10", "11", "12", "11", "9", "8"])
    signals = generate_signals(candles, fast_window=2, slow_window=3)
    assert [(signal.side, signal.candle_index) for signal in signals] == [("buy", 3), ("sell", 6)]


def test_equal_sma_values_do_not_repeat_signals() -> None:
    candles = candles_from_closes(["10", "10", "10", "10", "10", "10"])
    assert generate_signals(candles, fast_window=2, slow_window=3) == []
