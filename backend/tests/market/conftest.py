"""Shared fixtures for market data tests. No network calls anywhere."""

import json
import random
from datetime import date

import pytest
from massive.exceptions import BadResponse
from massive.rest.models import GroupedDailyAgg, TickerSnapshot

from app.market.cache import PriceCache

NOT_AUTHORIZED_BODY = json.dumps(
    {
        "status": "NOT_AUTHORIZED",
        "request_id": "abc",
        "message": "You are not entitled to this data. Please upgrade your plan.",
    }
)
RATE_LIMIT_BODY = json.dumps(
    {"status": "ERROR", "error": "You've exceeded the maximum requests per minute."}
)
TODAY = date(2026, 11, 30)  # a Monday


def snapshot_json(
    ticker: str,
    *,
    last: float | None = None,
    minute: float | None = None,
    day: float | None = None,
    prev: float | None = None,
    updated: int | None = 1764424800_000_000_000,
) -> dict:
    """Build a snapshot dict shaped like the Massive v2 API response."""
    d: dict = {"ticker": ticker, "todaysChange": 0.0, "todaysChangePerc": 0.0}
    if updated is not None:
        d["updated"] = updated
    if day is not None:
        d["day"] = {"o": day, "h": day, "l": day, "c": day, "v": 1000, "vw": day}
    if prev is not None:
        d["prevDay"] = {"o": prev, "h": prev, "l": prev, "c": prev, "v": 1000, "vw": prev}
    if minute is not None:
        d["min"] = {"o": minute, "h": minute, "l": minute, "c": minute, "v": 10, "vw": minute,
                    "av": 1000, "n": 5, "t": 1764424740000}
    if last is not None:
        d["lastTrade"] = {"p": last, "s": 100, "x": 4, "t": 1764424799123456789}
    return d


class FakeMassiveClient:
    """Stands in for massive.RESTClient. Returns real SDK model objects."""

    def __init__(self) -> None:
        self.snapshots: dict[str, dict] = {}
        self.grouped: dict[str, list[dict]] = {}  # ISO date -> bars
        self.snapshot_error: Exception | None = None
        self.grouped_error: Exception | None = None
        self.calls: list[tuple] = []

    # snapshot plan access
    def deny_snapshots(self) -> None:
        self.snapshot_error = BadResponse(NOT_AUTHORIZED_BODY)

    def get_snapshot_all(self, market_type, tickers=None, **kwargs):
        self.calls.append(("get_snapshot_all", market_type, tuple(tickers or ())))
        if self.snapshot_error:
            raise self.snapshot_error
        wanted = tickers or list(self.snapshots)
        return [TickerSnapshot.from_dict(self.snapshots[t]) for t in wanted if t in self.snapshots]

    def get_snapshot_ticker(self, market_type, ticker, **kwargs):
        self.calls.append(("get_snapshot_ticker", market_type, ticker))
        if self.snapshot_error:
            raise self.snapshot_error
        if ticker not in self.snapshots:
            raise BadResponse(json.dumps({"status": "NOT_FOUND", "message": "Ticker not found"}))
        return TickerSnapshot.from_dict(self.snapshots[ticker])

    def get_grouped_daily_aggs(self, date, adjusted=None, **kwargs):
        self.calls.append(("get_grouped_daily_aggs", date))
        if self.grouped_error:
            raise self.grouped_error
        return [GroupedDailyAgg.from_dict(b) for b in self.grouped.get(date, [])]

    def count(self, name: str) -> int:
        return sum(1 for c in self.calls if c[0] == name)


def bar(ticker: str, close: float) -> dict:
    return {"T": ticker, "o": close, "h": close, "l": close, "c": close, "v": 1000,
            "vw": close, "t": 1764277200000, "n": 10}


@pytest.fixture
def cache() -> PriceCache:
    return PriceCache()


@pytest.fixture
def rng() -> random.Random:
    return random.Random(42)


@pytest.fixture
def fake_client() -> FakeMassiveClient:
    client = FakeMassiveClient()
    client.snapshots = {
        "AAPL": snapshot_json("AAPL", last=193.12, minute=193.1, day=193.0, prev=191.58),
        "MSFT": snapshot_json("MSFT", last=421.5, minute=421.0, day=420.0, prev=418.0),
        "NVDA": snapshot_json("NVDA", last=141.25, minute=141.0, day=140.5, prev=139.0),
        "TSLA": snapshot_json("TSLA", last=251.0, minute=250.5, day=250.0, prev=248.0),
    }
    # Friday 27th and Wednesday 25th have data; Sat/Sun empty; Thanksgiving (26th) empty.
    client.grouped = {
        "2026-11-27": [bar("AAPL", 191.58), bar("MSFT", 418.0), bar("NVDA", 139.0),
                       bar("PYPL", 70.0)],
        "2026-11-25": [bar("AAPL", 189.9), bar("MSFT", 415.0), bar("NVDA", 137.5)],
    }
    return client
