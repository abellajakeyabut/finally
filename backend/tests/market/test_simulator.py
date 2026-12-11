import asyncio
import math
import random
import statistics

import pytest

from app.market import simulator as sim
from app.market.cache import PriceCache
from app.market.seeds import DEFAULT_TICKERS, SEEDS, seed_for
from app.market.simulator import DT, SimulatorDataSource


@pytest.fixture
def source(cache, rng) -> SimulatorDataSource:
    return SimulatorDataSource(cache, rng=rng)


@pytest.fixture
def no_events(monkeypatch):
    monkeypatch.setattr(sim, "EVENT_PROB", 0.0)


async def seeded(source: SimulatorDataSource, tickers: list[str]) -> SimulatorDataSource:
    for t in tickers:
        assert await source.add_ticker(t)
    return source


def log_returns(source: SimulatorDataSource, tickers: list[str], steps: int) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {t: [] for t in tickers}
    for _ in range(steps):
        before = {t: source.prices[t] for t in tickers}
        source.step()
        for t in tickers:
            out[t].append(math.log(source.prices[t] / before[t]))
    return out


# ---- seeding ----------------------------------------------------------------

async def test_start_seeds_the_cache(source, cache):
    await source.start(["AAPL", "MSFT"])
    try:
        for t in ("AAPL", "MSFT"):
            u = cache.get(t)
            assert u is not None
            assert u.price == SEEDS[t].price
            assert u.open_price == u.price
            assert u.previous_price == u.price
    finally:
        await source.stop()


async def test_start_with_all_default_tickers(source, cache):
    await source.start(DEFAULT_TICKERS)
    try:
        assert set(cache.all()) == set(DEFAULT_TICKERS)
    finally:
        await source.stop()


def test_default_tickers_match_plan():
    assert set(DEFAULT_TICKERS) == {"AAPL", "GOOGL", "MSFT", "AMZN", "TSLA",
                                    "NVDA", "META", "JPM", "V", "NFLX"}


# ---- price dynamics -----------------------------------------------------------

async def test_prices_stay_positive(source):
    await seeded(source, DEFAULT_TICKERS)
    for _ in range(10_000):
        source.step()
    assert all(p > 0 for p in source.prices.values())
    assert all(math.isfinite(p) for p in source.prices.values())


async def test_prices_move(source):
    await seeded(source, DEFAULT_TICKERS)
    before = dict(source.prices)
    source.step()
    assert any(source.prices[t] != before[t] for t in before)


async def test_step_writes_every_ticker_to_cache(source, cache):
    await seeded(source, ["AAPL", "MSFT", "JPM"])
    v = cache.version
    source.step()
    assert cache.version == v + 3
    for t in ("AAPL", "MSFT", "JPM"):
        assert cache.get_price(t) == source.prices[t]
        assert cache.get(t).previous_price == SEEDS[t].price


async def test_step_with_no_tickers_is_noop(source, cache):
    source.step()
    assert cache.version == 0


async def test_volatility_is_about_right(source, no_events):
    await seeded(source, ["AAPL", "NVDA"])
    rets = log_returns(source, ["AAPL", "NVDA"], 20_000)
    for t in ("AAPL", "NVDA"):
        expected = SEEDS[t].sigma * math.sqrt(DT)
        assert statistics.stdev(rets[t]) == pytest.approx(expected, rel=0.05)


async def test_correlation_structure(source, no_events):
    tickers = ["AAPL", "MSFT", "JPM", "V", "PYPL"]
    await seeded(source, tickers)
    rets = log_returns(source, tickers, 20_000)
    corr = statistics.correlation
    assert corr(rets["AAPL"], rets["MSFT"]) == pytest.approx(0.65, abs=0.05)  # same sector
    assert corr(rets["JPM"], rets["V"]) == pytest.approx(0.65, abs=0.05)  # same sector
    assert corr(rets["AAPL"], rets["JPM"]) == pytest.approx(0.35, abs=0.05)  # cross sector
    assert corr(rets["PYPL"], rets["AAPL"]) == pytest.approx(0.35, abs=0.05)  # no sector
    assert corr(rets["PYPL"], rets["JPM"]) == pytest.approx(0.35, abs=0.05)


async def test_events_fire(source, monkeypatch):
    monkeypatch.setattr(sim, "EVENT_PROB", 1.0)
    await seeded(source, ["AAPL"])
    rets = log_returns(source, ["AAPL"], 500)["AAPL"]
    gbm_margin = 0.005  # ~20 standard deviations of AAPL's per-tick GBM move
    simple = [math.expm1(r) for r in rets]
    assert all(abs(r) >= sim.EVENT_MIN - gbm_margin for r in simple)
    assert all(abs(r) <= sim.EVENT_MAX + gbm_margin for r in simple)
    ups = sum(r > 0 for r in simple)
    assert 150 < ups < 350  # up and down roughly equally likely


async def test_events_are_rare_by_default(source):
    await seeded(source, ["AAPL"])
    rets = log_returns(source, ["AAPL"], 20_000)["AAPL"]
    big = sum(abs(r) > 0.015 for r in rets)
    # Expected 20_000 * 0.0008 = 16 events; GBM alone never moves 1.5% in a tick.
    assert 3 <= big <= 40


async def test_deterministic_with_same_seed():
    paths = []
    for _ in range(2):
        s = SimulatorDataSource(PriceCache(), rng=random.Random(42))
        await seeded(s, DEFAULT_TICKERS)
        path = []
        for _ in range(200):
            s.step()
            path.append(tuple(s.prices.values()))
        paths.append(path)
    assert paths[0] == paths[1]


async def test_different_seeds_diverge():
    a = SimulatorDataSource(PriceCache(), rng=random.Random(1))
    b = SimulatorDataSource(PriceCache(), rng=random.Random(2))
    for s in (a, b):
        await seeded(s, ["AAPL"])
        s.step()
    assert a.prices["AAPL"] != b.prices["AAPL"]


async def test_open_price_fixed_after_many_steps(source, cache):
    await seeded(source, ["AAPL"])
    for _ in range(1_000):
        source.step()
    u = cache.get("AAPL")
    assert u.open_price == SEEDS["AAPL"].price
    assert u.price != u.open_price


# ---- ticker management --------------------------------------------------------

async def test_unknown_ticker_gets_stable_seed(source, cache):
    assert await source.add_ticker("PYPL")
    price = cache.get_price("PYPL")
    assert 20 <= price <= 400
    other = SimulatorDataSource(PriceCache())
    assert await other.add_ticker("PYPL")
    assert other.prices["PYPL"] == price
    seed = seed_for("PYPL")
    assert seed.sector is None
    assert 0.25 <= seed.sigma <= 0.45


def test_unknown_tickers_get_different_seeds():
    assert seed_for("PYPL") != seed_for("SHOP")


@pytest.mark.parametrize("ticker", ["BRK.B", "V", "ABCDEFGHIJ"])
async def test_valid_symbols_accepted(source, ticker):
    assert await source.add_ticker(ticker)


@pytest.mark.parametrize("ticker", ["123", "", "aapl", "1ABC", "ABCDEFGHIJK", "AA PL", ".A", "AB-C"])
async def test_invalid_ticker_rejected(source, cache, ticker):
    assert await source.add_ticker(ticker) is False
    assert ticker not in cache


async def test_add_existing_ticker_keeps_price(source, cache):
    await seeded(source, ["AAPL"])
    for _ in range(10):
        source.step()
    price = source.prices["AAPL"]
    version = cache.version
    assert await source.add_ticker("AAPL")
    assert source.prices["AAPL"] == price
    assert cache.version == version


async def test_remove_ticker(source, cache):
    await seeded(source, ["AAPL", "MSFT"])
    source.remove_ticker("AAPL")
    assert "AAPL" not in source.prices
    assert cache.get("AAPL") is None
    for _ in range(5):
        source.step()
    assert cache.get("AAPL") is None
    assert cache.get("MSFT") is not None


async def test_remove_unknown_ticker_is_safe(source):
    source.remove_ticker("NOPE")


async def test_readd_after_remove_restarts_from_seed(source, cache):
    await seeded(source, ["AAPL"])
    for _ in range(50):
        source.step()
    source.remove_ticker("AAPL")
    assert await source.add_ticker("AAPL")
    assert cache.get("AAPL").price == SEEDS["AAPL"].price
    assert cache.get("AAPL").open_price == SEEDS["AAPL"].price


# ---- background task ----------------------------------------------------------

async def test_background_task_ticks_and_stops(source, cache, monkeypatch):
    monkeypatch.setattr(sim, "TICK_SECONDS", 0.02)
    await source.start(["AAPL", "MSFT"])
    assert source.running
    v0 = cache.version
    await asyncio.sleep(0.2)
    assert cache.version - v0 >= 2 * 2  # at least two ticks of two tickers
    await source.stop()
    assert not source.running
    v1 = cache.version
    await asyncio.sleep(0.1)
    assert cache.version == v1


async def test_background_task_real_cadence(source, cache):
    await source.start(["AAPL"])
    v0 = cache.version
    await asyncio.sleep(1.1)
    await source.stop()
    assert cache.version - v0 >= 2


async def test_background_errors_are_swallowed(source, cache, monkeypatch):
    monkeypatch.setattr(sim, "TICK_SECONDS", 0.01)
    calls = {"n": 0}
    real_step = source.step

    def flaky_step():
        calls["n"] += 1
        if calls["n"] <= 2:
            raise RuntimeError("boom")
        real_step()

    monkeypatch.setattr(source, "step", flaky_step)
    await source.start(["AAPL"])
    await asyncio.sleep(0.15)
    assert source.running
    assert calls["n"] > 3
    assert cache.get_price("AAPL") != SEEDS["AAPL"].price
    await source.stop()


async def test_start_twice_does_not_spawn_second_task(source):
    await source.start(["AAPL"])
    first = source._task
    await source.start(["MSFT"])
    assert source._task is first
    assert set(source.prices) == {"AAPL", "MSFT"}
    await source.stop()


async def test_stop_without_start_is_safe(source):
    await source.stop()
    await source.stop()
