import pytest

from app.market import create_market_source
from app.market.cache import PriceCache
from app.market.massive import MassiveDataSource
from app.market.simulator import SimulatorDataSource


def test_missing_key_gives_simulator(monkeypatch):
    monkeypatch.delenv("MASSIVE_API_KEY", raising=False)
    assert isinstance(create_market_source(PriceCache()), SimulatorDataSource)


@pytest.mark.parametrize("value", ["", "   ", "\t\n"])
def test_empty_or_whitespace_key_gives_simulator(monkeypatch, value):
    monkeypatch.setenv("MASSIVE_API_KEY", value)
    assert isinstance(create_market_source(PriceCache()), SimulatorDataSource)


def test_set_key_gives_massive(monkeypatch):
    monkeypatch.setenv("MASSIVE_API_KEY", "  test-key  ")
    monkeypatch.delenv("MASSIVE_POLL_SECONDS", raising=False)
    cache = PriceCache()
    source = create_market_source(cache)
    assert isinstance(source, MassiveDataSource)
    assert source.cache is cache
    assert source.poll_seconds == 15.0
    assert source.client.API_KEY == "test-key"  # stripped before use


@pytest.mark.parametrize("raw,expected", [("5", 5.0), ("2.5", 2.5), ("abc", 15.0),
                                          ("0", 15.0), ("-3", 15.0), ("", 15.0)])
def test_poll_seconds_from_env(monkeypatch, raw, expected):
    monkeypatch.setenv("MASSIVE_API_KEY", "test-key")
    monkeypatch.setenv("MASSIVE_POLL_SECONDS", raw)
    assert create_market_source(PriceCache()).poll_seconds == expected
