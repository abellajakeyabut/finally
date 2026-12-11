"""Fixtures for service tests: a temp DB, a PriceCache with fixed prices and a fake market."""

import pytest

from app import db
from app.market import MarketDataSource, PriceCache


class FakeMarket(MarketDataSource):
    """Accepts any ticker except UNKNOWN; seeds the cache at 100.0."""

    def __init__(self, cache: PriceCache) -> None:
        super().__init__(cache)
        self.tickers: set[str] = set()
        self.removed: list[str] = []

    async def start(self, tickers):
        for t in tickers:
            await self.add_ticker(t)

    async def stop(self):
        pass

    async def add_ticker(self, ticker):
        if ticker == "UNKNOWN":
            return False
        self.tickers.add(ticker)
        if self.cache.get(ticker) is None:
            self.cache.update(ticker, 100.0)
        return True

    def remove_ticker(self, ticker):
        self.tickers.discard(ticker)
        self.removed.append(ticker)
        self.cache.remove(ticker)


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    db.init_db()


@pytest.fixture
def cache() -> PriceCache:
    c = PriceCache()
    c.update("AAPL", 200.0, open_price=190.0)
    c.update("MSFT", 400.0)
    return c


@pytest.fixture
def market(cache) -> FakeMarket:
    m = FakeMarket(cache)
    m.tickers = set(cache.all())
    return m
