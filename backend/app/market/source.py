from __future__ import annotations

import asyncio
import contextlib
from abc import ABC, abstractmethod

from .cache import PriceCache


class MarketDataError(Exception):
    """Base class for market data failures."""


class MarketDataUnavailable(MarketDataError):
    """Transient: network error, rate limit, provider outage. Routes map it to 503."""


class MarketDataAuthError(MarketDataError):
    """The provider rejected the API key. Startup falls back to the simulator."""


class MarketDataSource(ABC):
    """Contract between a price source and the rest of the backend.

    Rules every implementation follows:
      * Tickers passed in are already normalised (uppercase, stripped).
      * After start() returns, the cache holds a price for every ticker the
        source could price, so the first SSE event is never empty.
      * After add_ticker() returns True, the cache holds a price for it.
      * add_ticker() returns False for a ticker the source does not know, and
        raises MarketDataUnavailable when it cannot tell (network down).
      * After remove_ticker(), the ticker is never written to the cache again.
      * Errors inside the background loop are logged and swallowed. The loop
        never dies and the cache keeps its last good prices.
    """

    #: Shown in logs and /api/health: "simulator", "massive", "massive-eod".
    name: str = "abstract"

    def __init__(self, cache: PriceCache) -> None:
        self.cache = cache
        self._task: asyncio.Task | None = None

    @property
    @abstractmethod
    def tickers(self) -> set[str]:
        """The tickers this source is currently tracking."""

    @abstractmethod
    async def start(self, tickers: list[str]) -> None:
        """Seed the cache for these tickers and start the background task.
        Returns as soon as the initial prices are in the cache."""

    @abstractmethod
    async def add_ticker(self, ticker: str) -> bool:
        """Start tracking a ticker and write its first price. Idempotent."""

    @abstractmethod
    def remove_ticker(self, ticker: str) -> None:
        """Stop tracking a ticker and drop it from the cache. Idempotent."""

    async def stop(self) -> None:
        """Cancel the background task and wait for it to finish."""
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
