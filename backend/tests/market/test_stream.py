import json

from app.market import PriceCache
from app.routes import stream
from app.routes.stream import encode_prices_event


def test_encode_prices_event():
    c = PriceCache()
    c.update("MSFT", 420.0); c.update("AAPL", 190.0); c.update("AAPL", 190.5)
    msg = encode_prices_event(c)
    assert msg.startswith("data: ") and msg.endswith("\n\n")
    data = json.loads(msg[len("data: "):])
    assert [d["ticker"] for d in data] == ["AAPL", "MSFT"]
    assert data[0]["direction"] == "up" and data[0]["previous_price"] == 190.0


def test_encode_empty_cache():
    assert encode_prices_event(PriceCache()) == "data: []\n\n"


class FakeRequest:
    def __init__(self):
        self.disconnected = False

    async def is_disconnected(self):
        return self.disconnected


async def test_price_events_sends_on_change_and_heartbeat(monkeypatch):
    monkeypatch.setattr(stream, "PUSH_INTERVAL", 0.01)
    monkeypatch.setattr(stream, "HEARTBEAT_SECONDS", 0.05)
    cache = PriceCache()
    cache.update("AAPL", 100.0)
    req = FakeRequest()
    gen = stream.price_events(req, cache)

    assert (await anext(gen)) == "retry: 2000\n\n"
    assert (await anext(gen)).startswith("data: ")
    assert (await anext(gen)) == ": ping\n\n"          # nothing changed -> heartbeat
    cache.update("AAPL", 101.0)
    assert '"price":101.0' in (await anext(gen))
    req.disconnected = True
    assert [x async for x in gen] == []


async def test_endpoint_returns_sse_response():
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    resp = await stream.stream_prices(FakeRequest(), cache)
    assert resp.media_type == "text/event-stream"
    assert resp.headers["cache-control"] == "no-cache"
    assert resp.headers["x-accel-buffering"] == "no"
    gen = resp.body_iterator
    assert (await anext(gen)).startswith("retry:")
    assert json.loads((await anext(gen))[6:])[0]["ticker"] == "AAPL"
    await gen.aclose()


def test_route_registered_and_deps_wired():
    from fastapi.testclient import TestClient
    from app.main import app

    paths = set(app.openapi()["paths"])
    assert "/api/stream/prices" in paths and "/api/health" in paths
    with TestClient(app) as client:                     # runs lifespan
        body = client.get("/api/health").json()
        assert body == {"status": "ok", "market_source": "simulator", "tickers": 10}
