from __future__ import annotations

import asyncio
import logging
import math
import random
import time

from .cache import PriceCache
from .models import is_valid_ticker
from .seeds import Seed, seed_for
from .source import MarketDataSource

log = logging.getLogger(__name__)

TICK_SECONDS = 0.5
DT = 1 / (252 * 390)            # one trading minute per tick
SQRT_DT = math.sqrt(DT)
MU = 0.05                       # annual drift
W_MARKET = 0.35                 # variance share of the market factor
W_SECTOR = 0.30                 # variance share of the sector factor
EVENT_PROB = 0.0008             # per ticker, per tick
EVENT_MIN, EVENT_MAX = 0.02, 0.05

assert W_MARKET + W_SECTOR < 1


class SimulatorDataSource(MarketDataSource):
    name = "simulator"

    def __init__(
        self,
        cache: PriceCache,
        *,
        rng: random.Random | None = None,
        tick_seconds: float = TICK_SECONDS,
        event_prob: float = EVENT_PROB,
    ) -> None:
        super().__init__(cache)
        self.rng = rng or random.Random()
        self.tick_seconds = tick_seconds
        self.event_prob = event_prob
        self._prices: dict[str, float] = {}   # full precision, insertion-ordered
        self._seeds: dict[str, Seed] = {}

    # -- interface --------------------------------------------------------

    @property
    def tickers(self) -> set[str]:
        return set(self._prices)

    async def start(self, tickers: list[str]) -> None:
        for ticker in tickers:
            if not await self.add_ticker(ticker):
                log.warning("simulator: skipping invalid ticker %r", ticker)
        self._task = asyncio.create_task(self._run(), name="market-simulator")

    async def add_ticker(self, ticker: str) -> bool:
        if not is_valid_ticker(ticker):
            return False
        if ticker not in self._prices:
            seed = seed_for(ticker)
            self._seeds[ticker] = seed
            self._prices[ticker] = seed.price
            self.cache.update(ticker, seed.price, open_price=seed.price)
        return True

    def remove_ticker(self, ticker: str) -> None:
        self._prices.pop(ticker, None)
        self._seeds.pop(ticker, None)
        self.cache.remove(ticker)

    # -- engine -----------------------------------------------------------

    async def _run(self) -> None:
        while True:
            await asyncio.sleep(self.tick_seconds)
            try:
                self.step()
            except Exception:                       # never let the loop die
                log.exception("simulator step failed")

    def step(self, now: float | None = None) -> None:
        """Advance every ticker one tick. Synchronous with no awaits, so tests
        call it directly and nothing can add or remove tickers mid-step."""
        now = time.time() if now is None else now
        gauss = self.rng.gauss
        market = gauss(0.0, 1.0)
        sector_shocks: dict[str, float] = {}

        for ticker, price in self._prices.items():
            seed = self._seeds[ticker]

            if seed.sector is None:
                w_s, sector_shock = 0.0, 0.0
            else:
                w_s = W_SECTOR
                if seed.sector not in sector_shocks:   # draw once per sector per tick
                    sector_shocks[seed.sector] = gauss(0.0, 1.0)
                sector_shock = sector_shocks[seed.sector]

            z = (math.sqrt(W_MARKET) * market
                 + math.sqrt(w_s) * sector_shock
                 + math.sqrt(1.0 - W_MARKET - w_s) * gauss(0.0, 1.0))

            sigma = seed.sigma
            price *= math.exp((MU - 0.5 * sigma * sigma) * DT + sigma * SQRT_DT * z)

            if self.rng.random() < self.event_prob:
                move = self.rng.uniform(EVENT_MIN, EVENT_MAX)
                price *= (1.0 + move) if self.rng.random() < 0.5 else (1.0 - move)

            self._prices[ticker] = price
            self.cache.update(ticker, price, timestamp=now)
