"""Price update model shared by every market data source."""

from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class PriceUpdate:
    ticker: str
    price: float
    previous_price: float  # price before this update
    open_price: float  # baseline for daily change: prev close (Massive) or session start (simulator)
    timestamp: float  # Unix seconds

    @property
    def change_percent(self) -> float:
        if not self.open_price:
            return 0.0
        return (self.price - self.open_price) / self.open_price * 100

    @property
    def direction(self) -> str:
        if self.price > self.previous_price:
            return "up"
        if self.price < self.previous_price:
            return "down"
        return "flat"

    def to_dict(self) -> dict:
        return {
            **asdict(self),
            "price": round(self.price, 2),
            "previous_price": round(self.previous_price, 2),
            "open_price": round(self.open_price, 2),
            "change_percent": round(self.change_percent, 2),
            "direction": self.direction,
        }
