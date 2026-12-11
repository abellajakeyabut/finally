"""In-memory cache of the latest price per ticker.

The market data source is the only writer. Everything else (SSE, trades,
portfolio valuation, LLM context) reads from here. There is no lock: the whole
backend runs on one asyncio event loop and every write happens on that loop.
"""

import time

from .models import PriceUpdate


class PriceCache:
    def __init__(self) -> None:
        self._prices: dict[str, PriceUpdate] = {}
        self.version = 0  # increments on every write; lets SSE skip unchanged ticks

    def update(
        self,
        ticker: str,
        price: float,
        open_price: float | None = None,
        timestamp: float | None = None,
    ) -> PriceUpdate:
        prev = self._prices.get(ticker)
        update = PriceUpdate(
            ticker=ticker,
            price=price,
            previous_price=prev.price if prev else price,
            open_price=open_price or (prev.open_price if prev else price),
            timestamp=timestamp or time.time(),
        )
        self._prices[ticker] = update
        self.version += 1
        return update

    def get(self, ticker: str) -> PriceUpdate | None:
        return self._prices.get(ticker)

    def get_price(self, ticker: str) -> float | None:
        update = self._prices.get(ticker)
        return update.price if update else None

    def all(self) -> dict[str, PriceUpdate]:
        return dict(self._prices)

    def remove(self, ticker: str) -> None:
        if self._prices.pop(ticker, None) is not None:
            self.version += 1

    def __contains__(self, ticker: str) -> bool:
        return ticker in self._prices

    def __len__(self) -> int:
        return len(self._prices)
