"""Deterministic baseline strategy primitives."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Sequence

from .domain import Candle


@dataclass(frozen=True, slots=True)
class Signal:
    side: str
    candle_index: int
    signal_time: datetime

    def __post_init__(self) -> None:
        if self.side not in {"buy", "sell"}:
            raise ValueError("side must be buy or sell")
        if self.candle_index < 0:
            raise ValueError("candle_index must be non-negative")
        if self.signal_time.tzinfo is None or self.signal_time.utcoffset() is None:
            raise ValueError("signal_time must be timezone-aware UTC")
        if self.signal_time.astimezone(timezone.utc) != self.signal_time:
            raise ValueError("signal_time must be UTC")


def sma(values: Sequence[Decimal], window: int) -> list[Decimal | None]:
    if window <= 0:
        raise ValueError("window must be positive")
    result: list[Decimal | None] = [None] * len(values)
    for index in range(window - 1, len(values)):
        result[index] = sum(values[index - window + 1 : index + 1], Decimal("0")) / Decimal(window)
    return result


def generate_signals(candles: Sequence[Candle], fast_window: int, slow_window: int) -> list[Signal]:
    if fast_window <= 0 or slow_window <= 0 or fast_window >= slow_window:
        raise ValueError("fast_window must be positive and less than slow_window")
    closes = [candle.close for candle in candles]
    fast_values = sma(closes, fast_window)
    slow_values = sma(closes, slow_window)
    signals: list[Signal] = []
    for index in range(1, len(candles)):
        previous_fast = fast_values[index - 1]
        previous_slow = slow_values[index - 1]
        current_fast = fast_values[index]
        current_slow = slow_values[index]
        if None in (previous_fast, previous_slow, current_fast, current_slow):
            continue
        assert previous_fast is not None
        assert previous_slow is not None
        assert current_fast is not None
        assert current_slow is not None
        if previous_fast <= previous_slow and current_fast > current_slow:
            signals.append(Signal("buy", index, candles[index].open_time))
        elif previous_fast >= previous_slow and current_fast < current_slow:
            signals.append(Signal("sell", index, candles[index].open_time))
    return signals
