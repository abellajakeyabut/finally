"""Contract tests run against every MarketDataSource implementation."""

import random

import pytest

from app.market.cache import PriceCache
from app.market.massive import MassiveDataSource
from app.market.simulator import SimulatorDataSource
from app.market.source import MarketDataSource

from .conftest import TODAY, FakeMassiveClient


def make_simulator(cache: PriceCache, client: FakeMassiveClient) -> MarketDataSource:
    return SimulatorDataSource(cache, rng=random.Random(42))


def make_massive_snapshot(cache: PriceCache, client: FakeMassiveClient) -> MarketDataSource:
    return MassiveDataSource(cache, "k", client=client, today=lambda: TODAY)


def make_massive_eod(cache: PriceCache, client: FakeMassiveClient) -> MarketDataSource:
    client.deny_snapshots()
    return MassiveDataSource(cache, "k", client=client, today=lambda: TODAY)


@pytest.fixture(params=[make_simulator, make_massive_snapshot, make_massive_eod],
                ids=["simulator", "massive-snapshot", "massive-eod"])
async def source(request, cache, fake_client):
    src = request.param(cache, fake_client)
    yield src
    await src.stop()


def test_cannot_instantiate_abstract_base():
    with pytest.raises(TypeError):
        MarketDataSource(PriceCache())  # type: ignore[abstract]


def test_implementations_subclass_interface():
    assert issubclass(SimulatorDataSource, MarketDataSource)
    assert issubclass(MassiveDataSource, MarketDataSource)


async def test_start_fills_cache_for_every_ticker(source, cache):
    await source.start(["AAPL", "MSFT", "NVDA"])
    assert set(cache.all()) == {"AAPL", "MSFT", "NVDA"}
    for u in cache.all().values():
        assert u.price > 0
        assert u.open_price > 0


async def test_start_runs_background_task(source):
    await source.start(["AAPL"])
    assert source.running
    await source.stop()
    assert not source.running


async def test_add_ticker_puts_price_in_cache(source, cache):
    await source.start(["AAPL"])
    assert await source.add_ticker("NVDA") is True
    assert cache.get_price("NVDA") > 0


async def test_add_unknown_ticker_returns_false(source, cache):
    await source.start(["AAPL"])
    # "123" is malformed for the simulator and unknown to Massive.
    assert await source.add_ticker("123") is False
    assert cache.get("123") is None


async def test_add_ticker_is_idempotent(source, cache):
    await source.start(["AAPL"])
    price = cache.get_price("AAPL")
    assert await source.add_ticker("AAPL") is True
    assert cache.get_price("AAPL") == price


async def test_remove_ticker_drops_from_cache(source, cache):
    await source.start(["AAPL", "MSFT"])
    source.remove_ticker("AAPL")
    assert cache.get("AAPL") is None
    assert cache.get("MSFT") is not None
    source.remove_ticker("AAPL")  # removing twice is safe


async def test_prices_serialise_for_sse(source, cache):
    await source.start(["AAPL", "MSFT"])
    payload = [u.to_dict() for u in cache.all().values()]
    assert {p["ticker"] for p in payload} == {"AAPL", "MSFT"}
    for p in payload:
        assert p["direction"] in {"up", "down", "flat"}
