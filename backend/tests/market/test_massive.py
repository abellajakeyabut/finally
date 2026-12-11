import asyncio
from types import SimpleNamespace

import pytest
from massive.exceptions import BadResponse
from massive.rest.models import TickerSnapshot

from app.market import massive as massive_mod
from app.market.massive import (
    EOD_REFRESH_SECONDS,
    MAX_EOD_LOOKBACK_DAYS,
    PROBE_TICKER,
    MassiveDataSource,
    is_not_authorized,
    snapshot_price,
)

from .conftest import NOT_AUTHORIZED_BODY, RATE_LIMIT_BODY, TODAY, bar, snapshot_json


@pytest.fixture
def source(cache, fake_client) -> MassiveDataSource:
    return MassiveDataSource(cache, "test-key", poll_seconds=15, client=fake_client,
                             today=lambda: TODAY)


def snap(**kwargs) -> TickerSnapshot:
    return TickerSnapshot.from_dict(snapshot_json("AAPL", **kwargs))


# ---- helpers --------------------------------------------------------------------

def test_is_not_authorized():
    assert is_not_authorized(BadResponse(NOT_AUTHORIZED_BODY))
    assert not is_not_authorized(BadResponse(RATE_LIMIT_BODY))
    assert not is_not_authorized(RuntimeError("NOT_AUTHORIZED"))


@pytest.mark.parametrize(
    "kwargs,expected",
    [
        (dict(last=193.12, minute=193.1, day=193.0, prev=191.58), 193.12),
        (dict(minute=193.1, day=193.0, prev=191.58), 193.1),  # no lastTrade on plan
        (dict(last=0, minute=0, day=193.0, prev=191.58), 193.0),  # zeros are skipped
        (dict(last=0, minute=0, day=0, prev=191.58), 191.58),  # early morning, day cleared
        (dict(prev=191.58), 191.58),
        (dict(last=0, minute=0, day=0, prev=0), None),
        (dict(), None),
    ],
)
def test_snapshot_price_fallback_chain(kwargs, expected):
    assert snapshot_price(snap(**kwargs)) == expected


def test_client_created_from_api_key(cache):
    source = MassiveDataSource(cache, "my-key")
    assert source.client.API_KEY == "my-key"


# ---- snapshot mode --------------------------------------------------------------

async def test_start_snapshot_mode_seeds_cache(source, cache, fake_client):
    await source.start(["AAPL", "MSFT"])
    try:
        assert not source.eod_mode
        aapl = cache.get("AAPL")
        assert aapl.price == 193.12
        assert aapl.open_price == 191.58  # previous close is the daily-change baseline
        assert aapl.timestamp == pytest.approx(1764424800.0)  # ns -> s
        assert cache.get_price("MSFT") == 421.5
        # One call covers every ticker, sorted.
        assert fake_client.calls == [("get_snapshot_all", "stocks", ("AAPL", "MSFT"))]
    finally:
        await source.stop()


async def test_snapshot_missing_updated_uses_now(source, cache, fake_client, monkeypatch):
    fake_client.snapshots["AAPL"] = snapshot_json("AAPL", last=190.0, prev=189.0, updated=None)
    monkeypatch.setattr("app.market.cache.time.time", lambda: 555.0)
    await source.start(["AAPL"])
    await source.stop()
    assert cache.get("AAPL").timestamp == 555.0


async def test_snapshot_without_prev_day_keeps_existing_open(source, cache, fake_client):
    await source.start(["AAPL"])
    await source.stop()
    fake_client.snapshots["AAPL"] = snapshot_json("AAPL", last=195.0)
    await source.poll_once()
    u = cache.get("AAPL")
    assert u.price == 195.0
    assert u.previous_price == 193.12
    assert u.open_price == 191.58


async def test_poll_updates_prices(source, cache, fake_client):
    await source.start(["AAPL"])
    await source.stop()
    fake_client.snapshots["AAPL"] = snapshot_json("AAPL", last=194.0, prev=191.58)
    await source.poll_once()
    u = cache.get("AAPL")
    assert u.price == 194.0
    assert u.previous_price == 193.12
    assert u.direction == "up"


async def test_poll_exception_keeps_last_prices(source, cache, fake_client, monkeypatch):
    monkeypatch.setattr(source, "poll_seconds", 0.01)
    await source.start(["AAPL", "MSFT"])
    before = cache.all()
    fake_client.snapshot_error = BadResponse(RATE_LIMIT_BODY)
    await asyncio.sleep(0.08)
    assert source.running  # loop survived
    assert cache.all() == before
    # Recovers once the API does.
    fake_client.snapshot_error = None
    fake_client.snapshots["AAPL"] = snapshot_json("AAPL", last=200.0, prev=191.58)
    await asyncio.sleep(0.08)
    assert cache.get_price("AAPL") == 200.0
    await source.stop()


async def test_network_error_in_loop_is_swallowed(source, cache, fake_client, monkeypatch):
    monkeypatch.setattr(source, "poll_seconds", 0.01)
    await source.start(["AAPL"])
    fake_client.snapshot_error = ConnectionError("network down")
    await asyncio.sleep(0.05)
    assert source.running
    assert cache.get_price("AAPL") == 193.12
    await source.stop()


async def test_start_with_transient_error_does_not_crash(source, cache, fake_client, monkeypatch):
    fake_client.snapshot_error = BadResponse(RATE_LIMIT_BODY)
    monkeypatch.setattr(source, "poll_seconds", 0.01)
    await source.start(["AAPL"])
    assert not source.eod_mode
    assert source.running
    fake_client.snapshot_error = None
    await asyncio.sleep(0.05)
    assert cache.get_price("AAPL") == 193.12
    await source.stop()


async def test_start_with_no_tickers_still_detects_mode(source, cache, fake_client):
    await source.start([])
    await source.stop()
    assert fake_client.calls == [("get_snapshot_all", "stocks", (PROBE_TICKER,))]
    assert len(cache) == 0  # the probe ticker is not written
    assert not source.eod_mode


async def test_poll_with_no_tickers_makes_no_call(source, fake_client):
    await source.start([])
    await source.stop()
    fake_client.calls.clear()
    await source.poll_once()
    assert fake_client.calls == []


async def test_add_ticker_snapshot_mode(source, cache, fake_client):
    await source.start(["AAPL"])
    await source.stop()
    assert await source.add_ticker("NVDA")
    assert cache.get_price("NVDA") == 141.25
    assert "NVDA" in source.tickers
    assert ("get_snapshot_ticker", "stocks", "NVDA") in fake_client.calls
    fake_client.calls.clear()
    await source.poll_once()
    assert fake_client.calls == [("get_snapshot_all", "stocks", ("AAPL", "NVDA"))]


async def test_add_unknown_ticker_snapshot_mode(source, cache):
    await source.start(["AAPL"])
    await source.stop()
    assert await source.add_ticker("ZZZZ") is False
    assert "ZZZZ" not in cache
    assert "ZZZZ" not in source.tickers


async def test_add_ticker_with_empty_snapshot_rejected(source, cache, fake_client):
    await source.start(["AAPL"])
    await source.stop()
    fake_client.snapshots["DEAD"] = snapshot_json("DEAD", last=0, day=0, prev=0)
    assert await source.add_ticker("DEAD") is False
    assert "DEAD" not in cache
    assert "DEAD" not in source.tickers


async def test_add_ticker_client_returns_empty_list(source, cache, fake_client, monkeypatch):
    await source.start(["AAPL"])
    await source.stop()
    monkeypatch.setattr(fake_client, "get_snapshot_ticker", lambda *a, **k: [])
    assert await source.add_ticker("NVDA") is False


async def test_add_ticker_network_error_returns_false(source, fake_client, monkeypatch):
    await source.start(["AAPL"])
    await source.stop()

    def boom(*a, **k):
        raise ConnectionError("down")

    monkeypatch.setattr(fake_client, "get_snapshot_ticker", boom)
    assert await source.add_ticker("NVDA") is False


async def test_add_already_tracked_ticker_makes_no_call(source, fake_client):
    await source.start(["AAPL"])
    await source.stop()
    fake_client.calls.clear()
    assert await source.add_ticker("AAPL")
    assert fake_client.calls == []


async def test_remove_ticker(source, cache, fake_client):
    await source.start(["AAPL", "MSFT"])
    await source.stop()
    source.remove_ticker("AAPL")
    assert cache.get("AAPL") is None
    assert "AAPL" not in source.tickers
    fake_client.calls.clear()
    await source.poll_once()
    assert fake_client.calls == [("get_snapshot_all", "stocks", ("MSFT",))]
    assert cache.get("AAPL") is None


async def test_removed_ticker_not_written_back_by_in_flight_poll(source, cache, fake_client,
                                                                 monkeypatch):
    await source.start(["AAPL", "MSFT"])
    await source.stop()
    # Simulate the API returning AAPL even though it was just removed.
    real = fake_client.get_snapshot_all
    monkeypatch.setattr(fake_client, "get_snapshot_all",
                        lambda m, tickers=None, **k: real(m, tickers=["AAPL", "MSFT"]))
    source.remove_ticker("AAPL")
    await source.poll_once()
    assert cache.get("AAPL") is None


async def test_loop_uses_poll_interval(source, fake_client, monkeypatch):
    sleeps: list[float] = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) >= 2:
            raise asyncio.CancelledError

    monkeypatch.setattr(massive_mod.asyncio, "sleep", fake_sleep)
    await source.start(["AAPL"])
    with pytest.raises(asyncio.CancelledError):
        await source._task
    assert sleeps == [15, 15]


# ---- end-of-day mode ------------------------------------------------------------

async def test_403_at_start_switches_to_eod_mode(source, cache, fake_client):
    fake_client.deny_snapshots()
    await source.start(["AAPL", "MSFT"])
    await source.stop()
    assert source.eod_mode
    aapl = cache.get("AAPL")
    assert aapl.price == 191.58  # Friday close
    assert aapl.open_price == 189.9  # Wednesday close (Thanksgiving skipped)
    assert cache.get("MSFT").price == 418.0
    assert source.interval == EOD_REFRESH_SECONDS


async def test_eod_walks_past_empty_days(source, fake_client):
    fake_client.deny_snapshots()
    await source.start(["AAPL"])
    await source.stop()
    dates = [c[1] for c in fake_client.calls if c[0] == "get_grouped_daily_aggs"]
    # Mon start: Sun, Sat empty; Fri data; Thanksgiving empty; Wed data -> stop.
    assert dates == ["2026-11-29", "2026-11-28", "2026-11-27", "2026-11-26", "2026-11-25"]


async def test_eod_ticker_missing_from_prior_day_uses_latest_as_baseline(source, cache,
                                                                         fake_client):
    fake_client.deny_snapshots()
    await source.start(["PYPL"])
    await source.stop()
    u = cache.get("PYPL")
    assert u.price == 70.0
    assert u.open_price == 70.0
    assert u.change_percent == 0.0


async def test_eod_only_one_day_available(cache, fake_client):
    fake_client.deny_snapshots()
    fake_client.grouped = {"2026-11-27": [bar("AAPL", 191.58)]}
    source = MassiveDataSource(cache, "k", client=fake_client, today=lambda: TODAY)
    await source.start(["AAPL"])
    await source.stop()
    assert source.eod_mode
    assert cache.get("AAPL").price == 191.58
    assert fake_client.count("get_grouped_daily_aggs") == MAX_EOD_LOOKBACK_DAYS


async def test_eod_no_data_at_all_does_not_hang_or_crash(cache, fake_client):
    fake_client.deny_snapshots()
    fake_client.grouped = {}
    source = MassiveDataSource(cache, "k", client=fake_client, today=lambda: TODAY)
    await source.start(["AAPL"])
    assert source.running
    await source.stop()
    assert source.eod_mode
    assert len(cache) == 0
    assert fake_client.count("get_grouped_daily_aggs") == MAX_EOD_LOOKBACK_DAYS


def test_fetch_eod_raises_when_no_data(cache, fake_client):
    fake_client.grouped = {}
    source = MassiveDataSource(cache, "k", client=fake_client, today=lambda: TODAY)
    with pytest.raises(RuntimeError):
        source._fetch_eod()


async def test_eod_add_ticker_uses_cached_market_data(source, cache, fake_client):
    fake_client.deny_snapshots()
    await source.start(["AAPL"])
    await source.stop()
    calls_before = len(fake_client.calls)
    assert await source.add_ticker("NVDA")
    assert cache.get("NVDA").price == 139.0
    assert cache.get("NVDA").open_price == 137.5
    assert len(fake_client.calls) == calls_before  # no API call


async def test_eod_add_unknown_ticker(source, cache, fake_client):
    fake_client.deny_snapshots()
    await source.start(["AAPL"])
    await source.stop()
    assert await source.add_ticker("ZZZZ") is False
    assert "ZZZZ" not in cache
    assert "ZZZZ" not in source.tickers


async def test_eod_poll_refreshes(source, cache, fake_client):
    fake_client.deny_snapshots()
    await source.start(["AAPL"])
    await source.stop()
    fake_client.grouped["2026-11-29"] = [bar("AAPL", 199.0)]  # pretend a new day arrived
    await source.poll_once()
    u = cache.get("AAPL")
    assert u.price == 199.0
    assert u.open_price == 191.58
    assert u.previous_price == 191.58


async def test_eod_poll_error_keeps_last_prices(source, cache, fake_client):
    fake_client.deny_snapshots()
    await source.start(["AAPL"])
    await source.stop()
    fake_client.grouped_error = BadResponse(RATE_LIMIT_BODY)
    with pytest.raises(BadResponse):
        await source.poll_once()  # the loop catches this; see test below
    assert cache.get_price("AAPL") == 191.58


async def test_eod_loop_survives_errors(source, cache, fake_client, monkeypatch):
    fake_client.deny_snapshots()
    monkeypatch.setattr(massive_mod, "EOD_REFRESH_SECONDS", 0.01)
    await source.start(["AAPL"])
    fake_client.grouped_error = ConnectionError("down")
    await asyncio.sleep(0.05)
    assert source.running
    assert cache.get_price("AAPL") == 191.58
    await source.stop()


async def test_eod_skips_bars_without_ticker_or_close(source, cache, fake_client):
    fake_client.deny_snapshots()
    fake_client.grouped["2026-11-27"].append({"T": "BAD", "c": 0})
    fake_client.grouped["2026-11-27"].append({"c": 10.0})
    await source.start(["AAPL"])
    await source.stop()
    assert "BAD" not in source._eod
    assert None not in source._eod


async def test_eod_remove_ticker(source, cache, fake_client):
    fake_client.deny_snapshots()
    await source.start(["AAPL", "MSFT"])
    await source.stop()
    source.remove_ticker("AAPL")
    await source.poll_once()
    assert cache.get("AAPL") is None
    assert cache.get("MSFT") is not None


async def test_write_snapshot_ignores_untracked(source, cache):
    obj = SimpleNamespace(ticker="ZZZ", last_trade=SimpleNamespace(price=1.0), min=None,
                          day=None, prev_day=None, updated=None)
    assert source._write_snapshot(obj) is False
    assert "ZZZ" not in cache
