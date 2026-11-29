from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

Direction = Literal["up", "down", "flat"]

# US equity symbols: 1-5 letters, optional share class ("BRK.B").
TICKER_RE = re.compile(r"^[A-Z]{1,5}(\.[A-Z]{1,2})?$")


def normalize_ticker(raw: str) -> str:
    """'  aapl ' -> 'AAPL'. Every caller normalises before touching the market layer."""
    return raw.strip().upper()


def is_valid_ticker(ticker: str) -> bool:
    return bool(TICKER_RE.match(ticker))


@dataclass(frozen=True, slots=True)
class PriceUpdate:
    """One quote. Immutable: the cache replaces it on every write."""

    ticker: str
    price: float            # latest price, full precision
    previous_price: float   # price before this update (drives the flash colour)
    open_price: float       # baseline for daily change %
    timestamp: float        # Unix seconds

    @property
    def change(self) -> float:
        return self.price - self.open_price

    @property
    def change_percent(self) -> float:
        if self.open_price <= 0:
            return 0.0
        return (self.price - self.open_price) / self.open_price * 100

    @property
    def direction(self) -> Direction:
        # Compare at display precision so the UI never flashes green while
        # showing the same price in cents.
        now, before = round(self.price, 2), round(self.previous_price, 2)
        if now > before:
            return "up"
        if now < before:
            return "down"
        return "flat"

    def to_dict(self) -> dict:
        """The SSE / REST wire format. Rounding happens here and nowhere else."""
        return {
            "ticker": self.ticker,
            "price": round(self.price, 2),
            "previous_price": round(self.previous_price, 2),
            "open_price": round(self.open_price, 2),
            "change": round(self.change, 2),
            "change_percent": round(self.change_percent, 2),
            "direction": self.direction,
            "timestamp": round(self.timestamp, 3),
        }
