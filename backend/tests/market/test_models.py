import dataclasses

import pytest

from app.market.models import PriceUpdate


def make(price=101.0, previous=100.0, open_=100.0, ts=1_700_000_000.5):
    return PriceUpdate("AAPL", price, previous, open_, ts)


@pytest.mark.parametrize(
    "price,previous,expected",
    [(101.0, 100.0, "up"), (99.0, 100.0, "down"), (100.0, 100.0, "flat")],
)
def test_direction(price, previous, expected):
    assert make(price=price, previous=previous).direction == expected


def test_change_percent_against_open_price():
    assert make(price=110.0, open_=100.0).change_percent == pytest.approx(10.0)
    assert make(price=90.0, open_=100.0).change_percent == pytest.approx(-10.0)
    assert make(price=100.0, open_=100.0).change_percent == 0.0


def test_change_percent_zero_open_price_does_not_divide_by_zero():
    assert make(open_=0.0).change_percent == 0.0


def test_to_dict_keys_and_rounding():
    d = PriceUpdate("AAPL", 191.4249, 191.3051, 190.0, 1764424800.5).to_dict()
    assert set(d) == {"ticker", "price", "previous_price", "open_price", "timestamp",
                      "change_percent", "direction"}
    assert d["ticker"] == "AAPL"
    assert d["price"] == 191.42
    assert d["previous_price"] == 191.31
    assert d["open_price"] == 190.0
    assert d["timestamp"] == 1764424800.5  # timestamps are not rounded
    assert d["change_percent"] == round((191.4249 - 190.0) / 190.0 * 100, 2)
    assert d["direction"] == "up"


def test_to_dict_is_json_serialisable():
    import json

    json.dumps(make().to_dict())


def test_frozen():
    with pytest.raises(dataclasses.FrozenInstanceError):
        make().price = 5.0  # type: ignore[misc]
