import pytest
from app.market import PriceCache


def test_previous_and_open_tracking():
    c = PriceCache()
    c.update("AAPL", 100.0)
    c.update("AAPL", 101.0)
    c.update("AAPL", 102.0)
    q = c.get("AAPL")
    assert (q.price, q.previous_price, q.open_price) == (102.0, 101.0, 100.0)


def test_first_write_defines_baseline():
    q = PriceCache().update("AAPL", 50.0)
    assert q.price == q.previous_price == q.open_price == 50.0


def test_explicit_open_price_overrides():
    c = PriceCache()
    c.update("AAPL", 100.0, open_price=95.0)
    assert c.get("AAPL").open_price == 95.0
    c.update("AAPL", 101.0, open_price=None)
    assert c.get("AAPL").open_price == 95.0
    c.update("AAPL", 102.0, open_price=0.0)       # non-positive keeps baseline
    assert c.get("AAPL").open_price == 95.0


def test_timestamp_explicit_and_default():
    c = PriceCache()
    assert c.update("A", 1.0, timestamp=123.0).timestamp == 123.0
    assert c.update("B", 1.0).timestamp > 1e9


def test_version_and_remove():
    c = PriceCache()
    c.update("AAPL", 1.0); c.update("MSFT", 2.0)
    assert c.version == 2
    c.remove("AAPL"); c.remove("AAPL")          # second remove is a no-op
    assert c.version == 3 and "AAPL" not in c and len(c) == 1


def test_clear():
    c = PriceCache()
    c.clear()
    assert c.version == 0                        # clearing empty cache is a no-op
    c.update("AAPL", 1.0)
    c.clear()
    assert len(c) == 0 and c.version == 2


def test_getters():
    c = PriceCache()
    assert c.get("X") is None and c.get_price("X") is None
    c.update("X", 5.0)
    assert c.get_price("X") == 5.0 and c.tickers() == {"X"}


def test_snapshot_sorted():
    c = PriceCache()
    for t in ["MSFT", "AAPL", "JPM"]:
        c.update(t, 1.0)
    assert [q.ticker for q in c.snapshot()] == ["AAPL", "JPM", "MSFT"]


@pytest.mark.parametrize("bad", [0.0, -1.0, float("nan"), float("inf")])
def test_rejects_bad_prices(bad):
    with pytest.raises(ValueError):
        PriceCache().update("AAPL", bad)
