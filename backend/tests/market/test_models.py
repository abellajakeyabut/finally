import pytest
from app.market.models import PriceUpdate, is_valid_ticker, normalize_ticker


@pytest.mark.parametrize("price,prev,expected", [
    (101.0, 100.0, "up"), (99.0, 100.0, "down"), (100.0, 100.0, "flat"),
    (100.001, 100.0, "flat"),          # same at cent precision
])
def test_direction(price, prev, expected):
    assert PriceUpdate("AAPL", price, prev, 100.0, 0.0).direction == expected


def test_to_dict_rounds_and_has_all_keys():
    d = PriceUpdate("AAPL", 191.4237, 191.3011, 190.0, 1.0).to_dict()
    assert d == {"ticker": "AAPL", "price": 191.42, "previous_price": 191.3, "open_price": 190.0,
                 "change": 1.42, "change_percent": 0.75, "direction": "up", "timestamp": 1.0}


def test_change_percent_zero_open_is_safe():
    assert PriceUpdate("X", 1.0, 1.0, 0.0, 0.0).change_percent == 0.0


def test_change_and_percent():
    q = PriceUpdate("X", 110.0, 105.0, 100.0, 0.0)
    assert q.change == pytest.approx(10.0)
    assert q.change_percent == pytest.approx(10.0)


def test_frozen():
    q = PriceUpdate("X", 1.0, 1.0, 1.0, 0.0)
    with pytest.raises(Exception):
        q.price = 2.0  # type: ignore[misc]


@pytest.mark.parametrize("t,ok", [("AAPL", True), ("BRK.B", True), ("V", True),
                                  ("", False), ("123", False), ("TOOLONG", False), ("A$", False),
                                  ("aapl", False), ("A.", False)])
def test_ticker_validation(t, ok):
    assert is_valid_ticker(t) is ok


def test_normalize():
    assert normalize_ticker("  aapl ") == "AAPL"
