from app.market.cache import PriceCache


def test_first_update_uses_price_as_previous_and_open():
    cache = PriceCache()
    u = cache.update("AAPL", 190.0)
    assert u.previous_price == 190.0
    assert u.open_price == 190.0
    assert u.direction == "flat"


def test_previous_price_follows_earlier_value():
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    cache.update("AAPL", 191.0)
    u = cache.update("AAPL", 189.5)
    assert u.previous_price == 191.0
    assert u.direction == "down"


def test_open_price_kept_across_updates():
    cache = PriceCache()
    cache.update("AAPL", 190.0, open_price=188.0)
    cache.update("AAPL", 195.0)
    cache.update("AAPL", 185.0)
    assert cache.get("AAPL").open_price == 188.0


def test_open_price_can_be_replaced_explicitly():
    cache = PriceCache()
    cache.update("AAPL", 190.0, open_price=188.0)
    cache.update("AAPL", 192.0, open_price=191.0)  # e.g. Massive rolled to a new day
    assert cache.get("AAPL").open_price == 191.0


def test_timestamp_explicit_and_default(monkeypatch):
    cache = PriceCache()
    assert cache.update("AAPL", 1.0, timestamp=123.0).timestamp == 123.0
    monkeypatch.setattr("app.market.cache.time.time", lambda: 999.0)
    assert cache.update("AAPL", 2.0).timestamp == 999.0


def test_version_increments_on_every_write():
    cache = PriceCache()
    assert cache.version == 0
    cache.update("AAPL", 1.0)
    cache.update("AAPL", 1.0)
    cache.update("MSFT", 2.0)
    assert cache.version == 3
    cache.remove("AAPL")
    assert cache.version == 4


def test_remove_unknown_ticker_is_noop():
    cache = PriceCache()
    cache.remove("NOPE")
    assert cache.version == 0


def test_get_and_get_price():
    cache = PriceCache()
    assert cache.get("AAPL") is None
    assert cache.get_price("AAPL") is None
    cache.update("AAPL", 190.0)
    assert cache.get("AAPL").ticker == "AAPL"
    assert cache.get_price("AAPL") == 190.0


def test_remove():
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    cache.update("MSFT", 420.0)
    cache.remove("AAPL")
    assert cache.get("AAPL") is None
    assert "AAPL" not in cache
    assert set(cache.all()) == {"MSFT"}
    assert len(cache) == 1


def test_all_returns_a_copy():
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    snapshot = cache.all()
    snapshot.pop("AAPL")
    assert "AAPL" in cache
