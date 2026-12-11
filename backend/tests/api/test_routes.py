import asyncio
import json

import pytest

from app.api.routes import price_events
from app.db import DEFAULT_TICKERS
from app.market import PriceCache

PRICE_KEYS = {"ticker", "price", "previous_price", "open_price", "change_percent", "direction"}


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_startup_seeds_watchlist_and_snapshot(client):
    r = client.get("/api/watchlist")
    assert r.status_code == 200
    rows = r.json()
    assert [row["ticker"] for row in rows] == DEFAULT_TICKERS
    for row in rows:
        assert set(row) == PRICE_KEYS
        assert row["price"] > 0
    hist = client.get("/api/portfolio/history").json()
    assert len(hist) >= 1
    assert hist[0]["total_value"] == 10000.0 and "recorded_at" in hist[0]


def test_portfolio_initial(client):
    r = client.get("/api/portfolio")
    assert r.status_code == 200
    assert r.json() == {"cash_balance": 10000.0, "positions": [], "positions_value": 0.0,
                        "total_value": 10000.0, "unrealized_pnl": 0.0}


def test_add_and_remove_watchlist(client):
    r = client.post("/api/watchlist", json={"ticker": " pypl "})
    assert r.status_code == 201
    body = r.json()
    assert set(body) == PRICE_KEYS and body["ticker"] == "PYPL" and body["price"] > 0
    assert "PYPL" in [w["ticker"] for w in client.get("/api/watchlist").json()]
    assert client.app.state.prices.get("PYPL") is not None

    r = client.delete("/api/watchlist/pypl")
    assert r.status_code == 204 and r.content == b""
    assert "PYPL" not in [w["ticker"] for w in client.get("/api/watchlist").json()]
    assert client.app.state.prices.get("PYPL") is None


def test_add_duplicate(client):
    r = client.post("/api/watchlist", json={"ticker": "aapl"})
    assert r.status_code == 400 and r.json() == {"detail": "Already in watchlist"}


@pytest.mark.parametrize("ticker", ["123", "", "TOO-LONG-TICKER"])
def test_add_unknown(client, ticker):
    r = client.post("/api/watchlist", json={"ticker": ticker})
    assert r.status_code == 400 and r.json() == {"detail": "Unknown ticker"}


def test_add_missing_body_is_400(client):
    r = client.post("/api/watchlist", json={})
    assert r.status_code == 400 and isinstance(r.json()["detail"], str)


def test_remove_absent(client):
    r = client.delete("/api/watchlist/ZZZZ")
    assert r.status_code == 404 and r.json() == {"detail": "Not in watchlist"}


def test_buy_then_sell(client):
    r = client.post("/api/portfolio/trade", json={"ticker": "aapl", "quantity": 10, "side": "buy"})
    assert r.status_code == 200, r.text
    body = r.json()
    trade = body["trade"]
    assert set(trade) == {"id", "ticker", "side", "quantity", "price", "executed_at"}
    assert trade["ticker"] == "AAPL" and trade["side"] == "buy" and trade["quantity"] == 10
    assert body["cash_balance"] == pytest.approx(10000 - 10 * trade["price"])

    p = client.get("/api/portfolio").json()
    (pos,) = p["positions"]
    assert pos["ticker"] == "AAPL" and pos["quantity"] == 10
    assert pos["avg_cost"] == pytest.approx(trade["price"])
    assert set(pos) == {"ticker", "quantity", "avg_cost", "current_price", "market_value",
                        "unrealized_pnl", "unrealized_pnl_percent"}
    assert p["total_value"] == pytest.approx(p["cash_balance"] + p["positions_value"], abs=0.01)

    r = client.post("/api/portfolio/trade", json={"ticker": "AAPL", "quantity": 10, "side": "sell"})
    assert r.status_code == 200
    assert client.get("/api/portfolio").json()["positions"] == []


def test_trade_records_snapshot(client):
    before = len(client.get("/api/portfolio/history").json())
    client.post("/api/portfolio/trade", json={"ticker": "MSFT", "quantity": 1, "side": "buy"})
    assert len(client.get("/api/portfolio/history").json()) == before + 1


@pytest.mark.parametrize(
    "payload, detail",
    [
        ({"ticker": "AAPL", "quantity": 0, "side": "buy"}, "Quantity must be greater than 0"),
        ({"ticker": "AAPL", "quantity": -5, "side": "buy"}, "Quantity must be greater than 0"),
        ({"ticker": "PYPL", "quantity": 1, "side": "buy"},
         "No price available for PYPL. Add it to the watchlist first."),
    ],
)
def test_trade_errors_exact(client, payload, detail):
    r = client.post("/api/portfolio/trade", json=payload)
    assert r.status_code == 400 and r.json() == {"detail": detail}


def test_trade_insufficient_cash(client):
    r = client.post("/api/portfolio/trade",
                    json={"ticker": "AAPL", "quantity": 1_000_000, "side": "buy"})
    assert r.status_code == 400 and r.json()["detail"].startswith("Insufficient cash")


def test_trade_insufficient_shares(client):
    r = client.post("/api/portfolio/trade", json={"ticker": "AAPL", "quantity": 1, "side": "sell"})
    assert r.status_code == 400 and r.json()["detail"].startswith("Insufficient shares")


@pytest.mark.parametrize("payload", [
    {"ticker": "AAPL", "quantity": 1, "side": "hold"},
    {"ticker": "AAPL", "quantity": "lots", "side": "buy"},
    {"ticker": "AAPL", "side": "buy"},
])
def test_trade_bad_input(client, payload):
    r = client.post("/api/portfolio/trade", json=payload)
    assert r.status_code == 400 and isinstance(r.json()["detail"], str)


def test_remove_held_ticker_keeps_streaming(client):
    client.post("/api/portfolio/trade", json={"ticker": "NFLX", "quantity": 1, "side": "buy"})
    assert client.delete("/api/watchlist/NFLX").status_code == 204
    assert "NFLX" not in [w["ticker"] for w in client.get("/api/watchlist").json()]
    assert client.app.state.prices.get("NFLX") is not None
    (pos,) = client.get("/api/portfolio").json()["positions"]
    assert pos["ticker"] == "NFLX"
    # Selling the now-unwatched position stops it streaming.
    client.post("/api/portfolio/trade", json={"ticker": "NFLX", "quantity": 1, "side": "sell"})
    assert client.app.state.prices.get("NFLX") is None


def test_held_unwatched_ticker_streams_after_restart(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.setenv("DB_PATH", str(tmp_path / "restart.db"))
    monkeypatch.setenv("MASSIVE_API_KEY", "")
    with TestClient(app) as c:
        c.post("/api/portfolio/trade", json={"ticker": "JPM", "quantity": 1, "side": "buy"})
        c.delete("/api/watchlist/JPM")
    with TestClient(app) as c:
        assert c.app.state.prices.get("JPM") is not None


def test_chat_router_included(client):
    r = client.post("/api/chat", json={"message": "hello"})
    assert r.status_code == 200
    assert "message" in r.json()


async def test_price_events_batches_and_skips_unchanged():
    cache = PriceCache()
    cache.update("AAPL", 100.0)
    cache.update("MSFT", 200.0)
    ticks = {"n": 0}

    async def disconnected():
        ticks["n"] += 1
        return ticks["n"] > 3

    gen = price_events(cache, disconnected, interval=0)
    out = [chunk async for chunk in gen]
    assert out[0].startswith("retry:")
    data = [c for c in out if c.startswith("data: ")]
    assert len(data) == 1  # cache unchanged after first event
    payload = json.loads(data[0][len("data: "):].strip())
    assert {p["ticker"] for p in payload} == {"AAPL", "MSFT"}
    assert set(payload[0]) == PRICE_KEYS | {"timestamp"}


async def test_price_events_emits_on_change():
    cache = PriceCache()
    cache.update("AAPL", 100.0)
    n = {"i": 0}

    async def disconnected():
        n["i"] += 1
        if n["i"] == 2:
            cache.update("AAPL", 101.0)
        return n["i"] > 3

    out = [c async for c in price_events(cache, disconnected, interval=0)]
    assert len([c for c in out if c.startswith("data: ")]) == 2
    await asyncio.sleep(0)


def test_stream_endpoint_headers(client):
    with client.stream("GET", "/api/stream/prices") as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        for line in r.iter_lines():
            if line.startswith("data: "):
                payload = json.loads(line[len("data: "):])
                assert {p["ticker"] for p in payload} >= set(DEFAULT_TICKERS)
                break
