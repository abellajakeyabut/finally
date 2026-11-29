import random

import pytest

from app.market import MarketDataSource, PriceCache
from app.market.massive import MassiveDataSource
from app.market.simulator import SimulatorDataSource

from .fakes import FakeMassiveClient, snap

UNIVERSE = ["AAPL", "MSFT", "PYPL"]


@pytest.fixture(params=["simulator", "massive"])
def src(request) -> MarketDataSource:
    cache = PriceCache()
    if request.param == "simulator":
        return SimulatorDataSource(cache, rng=random.Random(1))
    client = FakeMassiveClient(
        snapshots={t: snap(t, last=100.0 + i, prev=99.0) for i, t in enumerate(UNIVERSE)})
    return MassiveDataSource(cache, "k", client=client)


async def test_contract(src):
    await src.start(["AAPL", "MSFT"])
    assert {"AAPL", "MSFT"} <= src.cache.tickers()            # seeded on start
    assert await src.add_ticker("PYPL") and "PYPL" in src.cache
    assert await src.add_ticker("PYPL")                       # idempotent
    assert not await src.add_ticker("123")                    # unknown/invalid
    src.remove_ticker("MSFT"); src.remove_ticker("MSFT")      # idempotent
    assert "MSFT" not in src.cache and "MSFT" not in src.tickers
    await src.stop(); await src.stop()                        # idempotent


async def test_tickers_property_reflects_state(src):
    await src.start(["AAPL"])
    assert src.tickers == {"AAPL"}
    await src.add_ticker("PYPL")
    assert src.tickers == {"AAPL", "PYPL"}
    await src.stop()


def test_abstract_base_cannot_be_instantiated():
    with pytest.raises(TypeError):
        MarketDataSource(PriceCache())  # type: ignore[abstract]
