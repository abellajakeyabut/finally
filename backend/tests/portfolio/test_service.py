import pytest

from app import db
from app.db import TradeError
from app.portfolio import service


def test_empty_portfolio_summary(cache):
    s = service.portfolio_summary(cache)
    assert s == {"cash_balance": 10000.0, "positions": [], "positions_value": 0.0,
                 "total_value": 10000.0, "unrealized_pnl": 0.0}


def test_buy_updates_cash_position_and_snapshot(cache):
    body = service.place_trade(cache, " aapl ", "BUY", 10)
    assert body["cash_balance"] == pytest.approx(8000.0)
    t = body["trade"]
    assert (t["ticker"], t["side"], t["quantity"], t["price"]) == ("AAPL", "buy", 10, 200.0)
    assert set(t) >= {"id", "executed_at"}
    assert db.get_position("AAPL")["quantity"] == 10
    assert db.get_snapshots()[-1]["total_value"] == pytest.approx(10000.0)


def test_summary_pnl_math(cache):
    service.place_trade(cache, "AAPL", "buy", 10)
    cache.update("AAPL", 210.0)
    s = service.portfolio_summary(cache)
    (p,) = s["positions"]
    assert p == {"ticker": "AAPL", "quantity": 10, "avg_cost": 200.0, "current_price": 210.0,
                 "market_value": 2100.0, "unrealized_pnl": 100.0, "unrealized_pnl_percent": 5.0}
    assert s["positions_value"] == 2100.0
    assert s["total_value"] == pytest.approx(10100.0)
    assert s["unrealized_pnl"] == 100.0


def test_summary_falls_back_to_avg_cost_without_price(cache):
    service.place_trade(cache, "AAPL", "buy", 1)
    cache.remove("AAPL")
    (p,) = service.portfolio_summary(cache)["positions"]
    assert p["current_price"] == 200.0
    assert p["unrealized_pnl"] == 0.0


def test_sell_at_a_loss(cache):
    service.place_trade(cache, "AAPL", "buy", 10)
    cache.update("AAPL", 150.0)
    body = service.place_trade(cache, "AAPL", "sell", 4)
    assert body["cash_balance"] == pytest.approx(8000.0 + 600.0)
    pos = db.get_position("AAPL")
    assert pos["quantity"] == 6 and pos["avg_cost"] == 200.0


def test_sell_all_deletes_position(cache):
    service.place_trade(cache, "AAPL", "buy", 2.5)
    service.place_trade(cache, "AAPL", "sell", 2.5)
    assert db.get_position("AAPL") is None


@pytest.mark.parametrize("qty", [0, -1, 0.00001])
def test_non_positive_quantity(cache, qty):
    with pytest.raises(TradeError, match="Quantity must be greater than 0"):
        service.place_trade(cache, "AAPL", "buy", qty)


def test_bad_side(cache):
    with pytest.raises(TradeError):
        service.place_trade(cache, "AAPL", "hold", 1)


def test_no_price(cache):
    with pytest.raises(TradeError) as e:
        service.place_trade(cache, "pypl", "buy", 1)
    assert str(e.value) == "No price available for PYPL. Add it to the watchlist first."


def test_insufficient_cash(cache):
    with pytest.raises(TradeError, match="Insufficient cash"):
        service.place_trade(cache, "AAPL", "buy", 1000)
    assert db.get_cash() == 10000.0


def test_insufficient_shares(cache):
    with pytest.raises(TradeError, match="Insufficient shares"):
        service.place_trade(cache, "AAPL", "sell", 1)


def test_failed_trade_records_no_snapshot(cache):
    before = len(db.get_snapshots())
    with pytest.raises(TradeError):
        service.place_trade(cache, "AAPL", "sell", 1)
    assert len(db.get_snapshots()) == before


async def test_add_watch(cache, market):
    entry = await service.add_watch(cache, market, " pypl")
    assert entry["ticker"] == "PYPL" and entry["price"] == 100.0
    assert set(entry) == {"ticker", "price", "previous_price", "open_price",
                          "change_percent", "direction"}
    assert "PYPL" in db.get_watchlist()
    assert "PYPL" in market.tickers


async def test_add_watch_duplicate(cache, market):
    with pytest.raises(ValueError, match="Already in watchlist"):
        await service.add_watch(cache, market, "AAPL")


async def test_add_watch_unknown(cache, market):
    with pytest.raises(ValueError, match="Unknown ticker"):
        await service.add_watch(cache, market, "unknown")
    assert "UNKNOWN" not in db.get_watchlist()


def test_remove_watch_not_held_stops_streaming(cache, market):
    service.remove_watch(cache, market, "msft")
    assert "MSFT" not in db.get_watchlist()
    assert market.removed == ["MSFT"]
    assert cache.get("MSFT") is None


def test_remove_watch_held_keeps_streaming(cache, market):
    service.place_trade(cache, "AAPL", "buy", 1)
    service.remove_watch(cache, market, "AAPL")
    assert "AAPL" not in db.get_watchlist()
    assert market.removed == []
    assert cache.get_price("AAPL") == 200.0
    assert "AAPL" in db.tracked_tickers()


def test_remove_watch_absent(cache, market):
    with pytest.raises(KeyError):
        service.remove_watch(cache, market, "ZZZ")


def test_closing_unwatched_position_stops_streaming(cache, market):
    service.place_trade(cache, "AAPL", "buy", 1, market)
    service.remove_watch(cache, market, "AAPL")
    service.place_trade(cache, "AAPL", "sell", 1, market)
    assert market.removed == ["AAPL"]
    assert cache.get("AAPL") is None


def test_closing_watched_position_keeps_streaming(cache, market):
    service.place_trade(cache, "AAPL", "buy", 1, market)
    service.place_trade(cache, "AAPL", "sell", 1, market)
    assert market.removed == []


def test_record_snapshot(cache):
    assert service.record_snapshot(cache) == 10000.0
    assert db.get_snapshots()[-1]["total_value"] == 10000.0
