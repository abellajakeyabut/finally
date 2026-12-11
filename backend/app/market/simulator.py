"""Market simulator: correlated geometric Brownian motion with random jump events.

Used when MASSIVE_API_KEY is not set. See planning/MARKET_SIMULATOR.md.
"""

import asyncio
import logging
import math
import random
import re
import time

from .cache import PriceCache
from .seeds import seed_for
from .source import MarketDataSource

log = logging.getLogger(__name__)

TICK_SECONDS = 0.5
DT = 1 / (252 * 390)  # one trading minute per tick
MU = 0.05
W_MARKET = 0.35
W_SECTOR = 0.30
EVENT_PROB = 0.0008
EVENT_MIN, EVENT_MAX = 0.02, 0.05
TICKER_RE = re.compile(r"^[A-Z][A-Z.]{0,9}$")


class SimulatorDataSource(MarketDataSource):
    def __init__(self, cache: PriceCache, rng: random.Random | None = None) -> None:
        super().__init__(cache)
        self.rng = rng or random.Random()
        self.prices: dict[str, float] = {}

    async def start(self, tickers: list[str]) -> None:
        for t in tickers:
            await self.add_ticker(t)
        if not self.running:
            self._task = asyncio.create_task(self._run(), name="market-simulator")

    async def add_ticker(self, ticker: str) -> bool:
        if not TICKER_RE.match(ticker):
            return False
        if ticker not in self.prices:
            price = seed_for(ticker).price
            self.prices[ticker] = price
            self.cache.update(ticker, price, open_price=price)
        return True

    def remove_ticker(self, ticker: str) -> None:
        self.prices.pop(ticker, None)
        self.cache.remove(ticker)

    async def _run(self) -> None:
        while True:
            await asyncio.sleep(TICK_SECONDS)
            try:
                self.step()
            except Exception:
                log.exception("Simulator step failed; keeping last prices")

    def step(self) -> None:
        """Advance every ticker by one tick. Synchronous, so tests can call it directly."""
        gauss = self.rng.gauss
        market = gauss(0, 1)
        sectors: dict[str, float] = {}
        now = time.time()
        sqrt_dt = math.sqrt(DT)

        for ticker, price in self.prices.items():
            seed = seed_for(ticker)
            if seed.sector is None:
                sector_shock, w_s = 0.0, 0.0
            else:
                if seed.sector not in sectors:
                    sectors[seed.sector] = gauss(0, 1)
                sector_shock, w_s = sectors[seed.sector], W_SECTOR
            z = (
                math.sqrt(W_MARKET) * market
                + math.sqrt(w_s) * sector_shock
                + math.sqrt(1 - W_MARKET - w_s) * gauss(0, 1)
            )

            sigma = seed.sigma
            price *= math.exp((MU - sigma**2 / 2) * DT + sigma * sqrt_dt * z)

            if self.rng.random() < EVENT_PROB:
                move = self.rng.uniform(EVENT_MIN, EVENT_MAX)
                price *= 1 + move if self.rng.random() < 0.5 else 1 - move

            self.prices[ticker] = price
            self.cache.update(ticker, price, timestamp=now)
