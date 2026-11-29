from app.market import PriceCache, create_market_source, start_market_source
from app.market.massive import MassiveDataSource
from app.market.simulator import SimulatorDataSource


def test_selection():
    c = PriceCache()
    assert isinstance(create_market_source(c, {}), SimulatorDataSource)
    assert isinstance(create_market_source(c, {"MASSIVE_API_KEY": "   "}), SimulatorDataSource)
    src = create_market_source(c, {"MASSIVE_API_KEY": "k", "MASSIVE_POLL_SECONDS": "5"})
    assert isinstance(src, MassiveDataSource) and src.poll_seconds == 5.0


def test_reads_os_environ_by_default(monkeypatch):
    monkeypatch.setenv("MASSIVE_API_KEY", "")
    assert isinstance(create_market_source(PriceCache()), SimulatorDataSource)
    monkeypatch.setenv("MASSIVE_API_KEY", "abc")
    assert isinstance(create_market_source(PriceCache()), MassiveDataSource)


def test_bad_poll_seconds_falls_back_to_default():
    src = create_market_source(PriceCache(), {"MASSIVE_API_KEY": "k", "MASSIVE_POLL_SECONDS": "fast"})
    assert src.poll_seconds == 15.0


def test_default_poll_seconds():
    src = create_market_source(PriceCache(), {"MASSIVE_API_KEY": "k"})
    assert src.poll_seconds == 15.0


def test_simulator_seed_is_reproducible():
    a = create_market_source(PriceCache(), {"SIMULATOR_SEED": "5"})
    b = create_market_source(PriceCache(), {"SIMULATOR_SEED": "5"})
    assert a.rng.random() == b.rng.random()


async def test_simulator_start_through_factory():
    cache = PriceCache()
    src = await start_market_source(cache, ["AAPL"], {})
    assert src.name == "simulator" and "AAPL" in cache
    await src.stop()


async def test_auth_failure_falls_back_to_simulator(monkeypatch):
    from massive.exceptions import BadResponse
    from .fakes import BAD_KEY, FakeMassiveClient

    monkeypatch.setattr("app.market.massive.RESTClient",
                        lambda api_key: FakeMassiveClient(snapshot_error=BadResponse(BAD_KEY)))
    cache = PriceCache()
    src = await start_market_source(cache, ["AAPL"], {"MASSIVE_API_KEY": "bad"})
    assert src.name == "simulator" and "AAPL" in cache
    await src.stop()
