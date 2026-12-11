"""Fixtures for LLM tests: temp DB, seeded price cache, fake market source, test app.

No network calls: the real LLM call is always monkeypatched.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db
from app.llm import router
from app.market import MarketDataSource, PriceCache

PRICES = {"AAPL": 200.0, "GOOGL": 175.0, "MSFT": 400.0, "NVDA": 800.0, "TSLA": 250.0}
KNOWN_EXTRA = {"PYPL": 60.0}


class FakeMarket(MarketDataSource):
    """Accepts tickers in PRICES/KNOWN_EXTRA; anything else is unknown."""

    def __init__(self, cache: PriceCache) -> None:
        super().__init__(cache)
        self.removed: list[str] = []

    async def start(self, tickers):
        for t in tickers:
            await self.add_ticker(t)

    async def add_ticker(self, ticker: str) -> bool:
        price = PRICES.get(ticker) or KNOWN_EXTRA.get(ticker)
        if price is None:
            return False
        self.cache.update(ticker, price)
        return True

    def remove_ticker(self, ticker: str) -> None:
        self.removed.append(ticker)
        self.cache.remove(ticker)


@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    db.init_db()
    return tmp_path / "test.db"


@pytest.fixture
def cache():
    c = PriceCache()
    for t, p in PRICES.items():
        c.update(t, p)
    return c


@pytest.fixture
def market(cache):
    return FakeMarket(cache)


@pytest.fixture
def app(tmp_db, cache, market):
    a = FastAPI()
    a.include_router(router)
    a.state.prices = cache
    a.state.market = market
    return a


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def mock_mode(monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")


@pytest.fixture
def real_mode(monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "false")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")


@pytest.fixture
def fake_llm(monkeypatch, real_mode):
    """Patch the LiteLLM call. Set .raw to the JSON string to return, or .error to raise."""

    class Fake:
        raw: str | None = '{"message": "ok", "trades": [], "watchlist_changes": []}'
        error: Exception | None = None
        calls: list = []

        def __call__(self, **kwargs):
            self.calls.append(kwargs)
            if self.error:
                raise self.error

            class Msg:
                content = self.raw

            class Choice:
                message = Msg()

            class Resp:
                choices = [Choice()]

            return Resp()

    fake = Fake()
    fake.calls = []
    monkeypatch.setattr("app.llm.client.completion", fake)
    return fake
