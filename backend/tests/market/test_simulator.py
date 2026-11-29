import asyncio
import math
import random
import statistics

from app.market import PriceCache
from app.market.seeds import SEEDS, seed_for
from app.market.simulator import DT, SimulatorDataSource

TICKERS = ["AAPL", "MSFT", "JPM"]


async def make(event_prob=0.0, seed=42, tickers=TICKERS):
    sim = SimulatorDataSource(PriceCache(), rng=random.Random(seed), event_prob=event_prob)
    for t in tickers:
        assert await sim.add_ticker(t)
    return sim


def log_returns(sim, ticker, n):
    out, prev = [], sim.cache.get_price(ticker)
    for _ in range(n):
        sim.step(now=0.0)
        cur = sim.cache.get_price(ticker)
        out.append(math.log(cur / prev)); prev = cur
    return out


async def test_start_seeds_cache_and_stop_cancels():
    sim = SimulatorDataSource(PriceCache(), tick_seconds=0.05)
    await sim.start(["AAPL", "MSFT"])
    q = sim.cache.get("AAPL")
    assert q.price == q.open_price == SEEDS["AAPL"].price
    v0 = sim.cache.version
    await asyncio.sleep(0.2)
    assert sim.cache.version >= v0 + 4            # >= 2 ticks x 2 tickers
    await sim.stop()
    v1 = sim.cache.version
    await asyncio.sleep(0.15)
    assert sim.cache.version == v1


async def test_start_skips_invalid_tickers():
    sim = SimulatorDataSource(PriceCache())
    await sim.start(["AAPL", "123"])
    assert sim.tickers == {"AAPL"}
    await sim.stop()


async def test_prices_positive_and_open_fixed():
    sim = await make(event_prob=0.01)
    for _ in range(10_000):
        sim.step(now=0.0)
    for t in TICKERS:
        q = sim.cache.get(t)
        assert q.price > 0 and q.open_price == SEEDS[t].price


async def test_volatility_matches_sigma():
    sim = await make()
    rets = log_returns(sim, "AAPL", 20_000)
    expected = SEEDS["AAPL"].sigma * math.sqrt(DT)
    assert abs(statistics.stdev(rets) - expected) / expected < 0.05


async def test_correlation_structure():
    sim = await make()
    series = {t: [] for t in TICKERS}
    prev = {t: sim.cache.get_price(t) for t in TICKERS}
    for _ in range(20_000):
        sim.step(now=0.0)
        for t in TICKERS:
            cur = sim.cache.get_price(t); series[t].append(math.log(cur / prev[t])); prev[t] = cur
    assert abs(statistics.correlation(series["AAPL"], series["MSFT"]) - 0.65) < 0.05
    assert abs(statistics.correlation(series["AAPL"], series["JPM"]) - 0.35) < 0.05


async def test_events_fire():
    sim = await make(event_prob=1.0)
    for r in log_returns(sim, "AAPL", 200):
        assert abs(r) > 0.015                      # >= 2% jump minus GBM noise margin


async def test_deterministic():
    a, b = await make(seed=7), await make(seed=7)
    for _ in range(100):
        a.step(now=0.0); b.step(now=0.0)
    assert [q.price for q in a.cache.snapshot()] == [q.price for q in b.cache.snapshot()]


async def test_unknown_and_invalid_tickers():
    sim = await make(tickers=[])
    assert await sim.add_ticker("PYPL")
    assert 20 <= sim.cache.get_price("PYPL") <= 400
    assert seed_for("PYPL") == seed_for("PYPL")
    assert not await sim.add_ticker("123")
    assert not await sim.add_ticker("")


async def test_add_ticker_idempotent_keeps_price():
    sim = await make(tickers=["AAPL"])
    for _ in range(5):
        sim.step(now=0.0)
    price = sim.cache.get_price("AAPL")
    assert await sim.add_ticker("AAPL")
    assert sim.cache.get_price("AAPL") == price


async def test_remove_is_permanent():
    sim = await make()
    sim.remove_ticker("AAPL")
    sim.step(now=0.0)
    assert "AAPL" not in sim.cache and "AAPL" not in sim.tickers


async def test_step_error_does_not_kill_loop(monkeypatch):
    sim = SimulatorDataSource(PriceCache(), tick_seconds=0.01)
    await sim.start(["AAPL"])
    calls = 0
    real = sim.step

    def flaky(now=None):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("boom")
        real(now)

    monkeypatch.setattr(sim, "step", flaky)
    await asyncio.sleep(0.1)
    assert calls > 1
    await sim.stop()


def test_seed_for_unknown_is_stable_and_bounded():
    s = seed_for("ZZZZ")
    assert s == seed_for("ZZZZ")
    assert 20 <= s.price <= 400 and 0.25 <= s.sigma <= 0.45 and s.sector is None
    assert seed_for("AAPL") is SEEDS["AAPL"]
