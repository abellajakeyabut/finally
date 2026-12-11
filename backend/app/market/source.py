"""Abstract interface every market data source implements."""

import asyncio
import contextlib
from abc import ABC, abstractmethod

from .cache import PriceCache


class MarketDataSource(ABC):
    """Contract between market data sources and the rest of the backend.

    Rules every implementation follows:

    - After ``start()`` returns, the cache holds a price for every ticker passed in.
    - After ``add_ticker()`` returns True, the cache holds a price for that ticker.
    - Errors inside the background loop are logged and swallowed; the loop never
      dies and the cache keeps its last good prices.
    - Tickers are uppercase. Callers normalise with ``ticker.strip().upper()``.
    """

    def __init__(self, cache: PriceCache) -> None:
        self.cache = cache
        self._task: asyncio.Task | None = None

    @abstractmethod
    async def start(self, tickers: list[str]) -> None:
        """Seed the cache for these tickers and start the background task. Returns immediately."""

    async def stop(self) -> None:
        """Cancel the background task and wait for it to finish."""
        task, self._task = self._task, None
        if task is None:
            return
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    @abstractmethod
    async def add_ticker(self, ticker: str) -> bool:
        """Start tracking a ticker and put its first price in the cache.

        Return False if the ticker is unknown; the route then returns 400.
        """

    @abstractmethod
    def remove_ticker(self, ticker: str) -> None:
        """Stop tracking a ticker and drop it from the cache."""

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()
