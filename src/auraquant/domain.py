"""Validated domain values shared by data, strategy, and accounting code."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class Candle:
    open_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal

    def __post_init__(self) -> None:
        if self.open_time.tzinfo is None or self.open_time.utcoffset() is None:
            raise ValueError("open_time must be timezone-aware UTC")
        if self.open_time.astimezone(timezone.utc) != self.open_time:
            raise ValueError("open_time must be UTC")
        for name in ("open", "high", "low", "close", "volume"):
            value = getattr(self, name)
            if not value.is_finite():
                raise ValueError(f"{name} must be finite")
        for name in ("open", "high", "low", "close"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if self.high < max(self.open, self.close):
            raise ValueError("high must be at least open and close")
        if self.low > min(self.open, self.close):
            raise ValueError("low must be at most open and close")
        if self.volume < 0:
            raise ValueError("volume must be non-negative")


@dataclass(frozen=True, slots=True)
class Trade:
    side: str
    signal_time: datetime
    fill_time: datetime
    price: Decimal
    quantity: Decimal
    fee: Decimal

    def __post_init__(self) -> None:
        if self.side not in {"buy", "sell"}:
            raise ValueError("side must be buy or sell")
        for name in ("signal_time", "fill_time"):
            value = getattr(self, name)
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(f"{name} must be timezone-aware UTC")
            if value.astimezone(timezone.utc) != value:
                raise ValueError(f"{name} must be UTC")
        for name in ("price", "quantity", "fee"):
            if not getattr(self, name).is_finite():
                raise ValueError(f"{name} must be finite")
        if self.price <= 0:
            raise ValueError("price must be positive")
        if self.quantity <= 0:
            raise ValueError("quantity must be positive")
        if self.fee < 0:
            raise ValueError("fee must be non-negative")


@dataclass(frozen=True, slots=True)
class RunConfig:
    initial_cash: Decimal
    fee_rate: Decimal
    slippage_rate: Decimal
    fast_window: int
    slow_window: int
    allocation_fraction: Decimal

    def __post_init__(self) -> None:
        for name in ("initial_cash", "fee_rate", "slippage_rate", "allocation_fraction"):
            if not getattr(self, name).is_finite():
                raise ValueError(f"{name} must be finite")
        if self.initial_cash <= 0:
            raise ValueError("initial_cash must be positive")
        if self.fee_rate < 0:
            raise ValueError("fee_rate must be non-negative")
        if self.slippage_rate < 0:
            raise ValueError("slippage_rate must be non-negative")
        if self.fast_window <= 0:
            raise ValueError("fast_window must be positive")
        if self.slow_window <= 0:
            raise ValueError("slow_window must be positive")
        if self.fast_window >= self.slow_window:
            raise ValueError("fast_window must be less than slow_window")
        if not Decimal("0") < self.allocation_fraction <= Decimal("1"):
            raise ValueError("allocation_fraction must be greater than 0 and at most 1")
