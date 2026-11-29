from __future__ import annotations

import math
import time

from .models import PriceUpdate


class PriceCache:
    """Latest quote per ticker. Written only by the active MarketDataSource.

    `version` increases on every write or removal, so the SSE loop can skip
    ticks where nothing changed without comparing prices.
    """

    def __init__(self) -> None:
        self._prices: dict[str, PriceUpdate] = {}
        self._version = 0

    # -- writes (market source only) -------------------------------------

    def update(
        self,
        ticker: str,
        price: float,
        *,
        open_price: float | None = None,
        timestamp: float | None = None,
    ) -> PriceUpdate:
        if not (math.isfinite(price) and price > 0):
            raise ValueError(f"invalid price for {ticker}: {price!r}")

        prev = self._prices.get(ticker)
        if open_price is None or not open_price > 0:
            # Keep the existing baseline; the first write defines it.
            open_price = prev.open_price if prev else price

        quote = PriceUpdate(
            ticker=ticker,
            price=price,
            previous_price=prev.price if prev else price,
            open_price=open_price,
            timestamp=timestamp if timestamp else time.time(),
        )
        self._prices[ticker] = quote
        self._version += 1
        return quote

    def remove(self, ticker: str) -> None:
        if self._prices.pop(ticker, None) is not None:
            self._version += 1

    def clear(self) -> None:
        if self._prices:
            self._prices.clear()
            self._version += 1

    # -- reads (everyone) ------------------------------------------------

    @property
    def version(self) -> int:
        return self._version

    def get(self, ticker: str) -> PriceUpdate | None:
        return self._prices.get(ticker)

    def get_price(self, ticker: str) -> float | None:
        quote = self._prices.get(ticker)
        return quote.price if quote else None

    def snapshot(self) -> list[PriceUpdate]:
        """All quotes, sorted by ticker so the wire order is stable."""
        return [self._prices[t] for t in sorted(self._prices)]

    def tickers(self) -> set[str]:
        return set(self._prices)

    def __contains__(self, ticker: object) -> bool:
        return ticker in self._prices

    def __len__(self) -> int:
        return len(self._prices)
