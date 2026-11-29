from datetime import date

import pytest
from massive.exceptions import BadResponse

from app.market import MarketDataAuthError, MarketDataUnavailable, PriceCache
from app.market.massive import MassiveDataSource, classify_bad_response

from .fakes import BAD_KEY, NOT_AUTHORIZED, FakeMassiveClient, snap

SAT_AFTER_THANKSGIVING = date(2026, 11, 28)


def source(client, **kw):
    return MassiveDataSource(PriceCache(), "test-key", client=client, **kw)


async def test_snapshot_mode_price_baseline_timestamp():
    client = FakeMassiveClient(snapshots={
        "AAPL": snap("AAPL", last=193.12, day=193.1, prev=191.58, updated=1_764_424_800_000_000_000)})
    src = source(client)
    await src.start(["AAPL"])
    q = src.cache.get("AAPL")
    assert (q.price, q.open_price, q.timestamp) == (193.12, 191.58, 1_764_424_800.0)
    assert src.name == "massive"
    await src.stop()


@pytest.mark.parametrize("kw,expected", [
    (dict(last=193.12, minute=193.0, day=192.0, prev=191.0), 193.12),
    (dict(minute=193.0, day=192.0, prev=191.0), 193.0),
    (dict(minute=0.0, day=192.0, prev=191.0), 192.0),
    (dict(minute=0.0, day=0.0, prev=191.0), 191.0),       # early morning reset
])
async def test_price_fallback_chain(kw, expected):
    src = source(FakeMassiveClient(snapshots={"AAPL": snap("AAPL", **kw)}))
    await src.start(["AAPL"])
    assert src.cache.get_price("AAPL") == expected
    await src.stop()


async def test_snapshot_without_any_price_is_skipped():
    src = source(FakeMassiveClient(snapshots={"AAPL": snap("AAPL")}))
    await src.start(["AAPL"])
    assert "AAPL" not in src.cache
    await src.stop()


async def test_one_call_per_poll_for_all_tickers():
    client = FakeMassiveClient(snapshots={t: snap(t, last=10.0, prev=9.0) for t in ["AAPL", "MSFT"]})
    src = source(client)
    await src.start(["MSFT", "AAPL"])
    await src.poll_once()
    assert client.calls == [("snapshot_all", ("AAPL", "MSFT"))] * 2
    await src.stop()


async def test_poll_updates_previous_price():
    client = FakeMassiveClient(snapshots={"AAPL": snap("AAPL", last=100.0, prev=99.0)})
    src = source(client)
    await src.start(["AAPL"])
    client.snapshots["AAPL"] = snap("AAPL", last=101.0, prev=99.0)
    await src.poll_once()
    q = src.cache.get("AAPL")
    assert (q.price, q.previous_price, q.direction) == (101.0, 100.0, "up")
    await src.stop()


async def test_empty_ticker_set_makes_no_calls():
    client = FakeMassiveClient()
    src = source(client)
    await src.start([])
    await src.poll_once()
    assert client.calls == []
    await src.stop()


async def test_free_plan_switches_to_eod_and_skips_holiday():
    client = FakeMassiveClient(
        snapshot_error=BadResponse(NOT_AUTHORIZED),
        grouped={"2026-11-27": {"AAPL": 191.0, "PYPL": 70.0},     # Fri
                 "2026-11-25": {"AAPL": 189.0}},                  # Wed (Thu = holiday)
    )
    src = source(client, today=lambda: SAT_AFTER_THANKSGIVING)
    await src.start(["AAPL"])
    assert src.name == "massive-eod"
    q = src.cache.get("AAPL")
    assert (q.price, q.open_price) == (191.0, 189.0)
    assert [c[1] for c in client.calls if c[0] == "grouped"] == ["2026-11-27", "2026-11-26", "2026-11-25"]

    n = len(client.calls)
    assert await src.add_ticker("PYPL") is True                    # from the in-memory table
    assert await src.add_ticker("ZZZZ") is False
    assert len(client.calls) == n                                  # no API calls
    await src.stop()


async def test_eod_lookback_is_bounded():
    client = FakeMassiveClient(snapshot_error=BadResponse(NOT_AUTHORIZED))
    src = source(client, today=lambda: SAT_AFTER_THANKSGIVING)
    await src.start(["AAPL"])                      # EOD load fails, logged, not raised
    assert len([c for c in client.calls if c[0] == "grouped"]) == 10
    assert "AAPL" not in src.cache
    with pytest.raises(MarketDataUnavailable):
        await src.add_ticker("AAPL")
    await src.stop()


async def test_bad_key_raises_auth_error():
    src = source(FakeMassiveClient(snapshot_error=BadResponse(BAD_KEY)))
    with pytest.raises(MarketDataAuthError):
        await src.start(["AAPL"])


async def test_network_error_at_start_does_not_crash():
    src = source(FakeMassiveClient(snapshot_error=ConnectionError("down")))
    await src.start(["AAPL"])
    assert "AAPL" not in src.cache
    await src.stop()


async def test_other_bad_response_at_start_does_not_crash():
    src = source(FakeMassiveClient(snapshot_error=BadResponse('{"status":"ERROR","error":"oops"}')))
    await src.start(["AAPL"])
    assert src.name == "massive"
    await src.stop()


async def test_poll_failure_keeps_last_prices():
    client = FakeMassiveClient(snapshots={"AAPL": snap("AAPL", last=100.0, prev=99.0)})
    src = source(client)
    await src.start(["AAPL"])
    client.snapshot_error = RuntimeError("boom")
    await src.poll_once()                                          # must not raise
    assert src.cache.get_price("AAPL") == 100.0
    await src.stop()


async def test_add_ticker_unknown_and_unavailable():
    client = FakeMassiveClient(snapshots={"AAPL": snap("AAPL", last=1.0, prev=1.0),
                                          "PYPL": snap("PYPL", last=70.0, prev=69.0)})
    src = source(client)
    await src.start(["AAPL"])
    assert await src.add_ticker("PYPL") is True and src.cache.get_price("PYPL") == 70.0
    assert await src.add_ticker("ZZZZ") is False
    client.snapshot_error = ConnectionError("down")
    with pytest.raises(MarketDataUnavailable):
        await src.add_ticker("NEWT")
    await src.stop()


async def test_add_ticker_rate_limited_is_unavailable():
    client = FakeMassiveClient(snapshots={"AAPL": snap("AAPL", last=1.0, prev=1.0)})
    src = source(client)
    await src.start(["AAPL"])
    client.snapshot_error = BadResponse(NOT_AUTHORIZED)
    with pytest.raises(MarketDataUnavailable):
        await src.add_ticker("NEWT")
    await src.stop()


async def test_add_ticker_already_tracked_makes_no_call():
    client = FakeMassiveClient(snapshots={"AAPL": snap("AAPL", last=1.0, prev=1.0)})
    src = source(client)
    await src.start(["AAPL"])
    n = len(client.calls)
    assert await src.add_ticker("AAPL") is True
    assert len(client.calls) == n
    await src.stop()


async def test_add_ticker_snapshot_without_price_is_unknown():
    client = FakeMassiveClient(snapshots={"NEWT": snap("NEWT")})
    src = source(client)
    await src.start([])
    assert await src.add_ticker("NEWT") is False
    assert "NEWT" not in src.tickers
    await src.stop()


async def test_removed_ticker_not_resurrected_by_in_flight_poll():
    src = source(FakeMassiveClient(snapshots={"AAPL": snap("AAPL", last=1.0, prev=1.0)}))
    await src.start(["AAPL"])
    src.remove_ticker("AAPL")
    assert src._write_snapshot(snap("AAPL", last=2.0, prev=1.0)) is False
    assert "AAPL" not in src.cache
    await src.stop()


@pytest.mark.parametrize("body,kind", [
    (NOT_AUTHORIZED, "not_entitled"),
    (BAD_KEY, "bad_key"),
    ('{"error":"API Key was not provided"}', "bad_key"),
    ('{"status":"NOT_FOUND"}', "not_found"),
    ("whatever", "other"),
])
def test_classify_bad_response(body, kind):
    assert classify_bad_response(BadResponse(body)) == kind


def test_poll_seconds_has_minimum():
    assert source(FakeMassiveClient(), poll_seconds=0.1).poll_seconds == 1.0
