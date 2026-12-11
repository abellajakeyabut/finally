"""Portfolio, trade and watchlist logic shared by the REST routes and the LLM router.

Signatures follow DECISIONS.md section 4. Keep them stable: app.llm depends on them.
"""

from __future__ import annotations

from app import db
from app.db import TradeError
from app.market import MarketDataSource, PriceCache


def normalize(ticker: str) -> str:
    return (ticker or "").strip().upper()


def _round(value: float) -> float:
    return round(value, 2)


def portfolio_summary(cache: PriceCache) -> dict:
    """The GET /api/portfolio body. Positions without a cached price are valued at avg_cost."""
    cash = db.get_cash()
    positions = []
    positions_value = 0.0
    total_pnl = 0.0
    for p in db.get_positions():
        qty = p["quantity"]
        avg = p["avg_cost"]
        price = cache.get_price(p["ticker"])
        if price is None:
            price = avg
        market_value = qty * price
        pnl = (price - avg) * qty
        pnl_pct = (price - avg) / avg * 100 if avg else 0.0
        positions_value += market_value
        total_pnl += pnl
        positions.append(
            {
                "ticker": p["ticker"],
                "quantity": qty,
                "avg_cost": avg,
                "current_price": price,
                "market_value": _round(market_value),
                "unrealized_pnl": _round(pnl),
                "unrealized_pnl_percent": _round(pnl_pct),
            }
        )
    return {
        "cash_balance": cash,
        "positions": positions,
        "positions_value": _round(positions_value),
        "total_value": _round(cash + positions_value),
        "unrealized_pnl": _round(total_pnl),
    }


def record_snapshot(cache: PriceCache) -> float:
    """Record the current total portfolio value and return it."""
    total = portfolio_summary(cache)["total_value"]
    db.record_snapshot(total)
    return total


def place_trade(
    cache: PriceCache,
    ticker: str,
    side: str,
    quantity: float,
    market: MarketDataSource | None = None,
) -> dict:
    """Execute a market order at the cached price. Returns the trade response body.

    Raises TradeError on any validation failure. If ``market`` is given and a sell
    closes a position in a ticker that is no longer on the watchlist, the ticker
    stops streaming (it is tracked only while in the watchlist or held).
    """
    ticker = normalize(ticker)
    side = (side or "").strip().lower()
    if side not in ("buy", "sell"):
        raise TradeError("Side must be 'buy' or 'sell'")
    try:
        quantity = round(float(quantity), 4)
    except (TypeError, ValueError):
        raise TradeError("Quantity must be greater than 0") from None
    if not quantity > 0:
        raise TradeError("Quantity must be greater than 0")
    if not ticker:
        raise TradeError("Ticker is required")

    price = cache.get_price(ticker)
    if price is None:
        raise TradeError(f"No price available for {ticker}. Add it to the watchlist first.")

    # A cached price means the ticker is already tracked by the market source, so a
    # newly bought position keeps streaming even if it is later removed from the watchlist.
    trade = db.execute_trade(ticker, side, quantity, price)

    if (
        market is not None
        and side == "sell"
        and db.get_position(ticker) is None
        and ticker not in db.get_watchlist()
    ):
        market.remove_ticker(ticker)

    record_snapshot(cache)
    return {"trade": trade, "cash_balance": db.get_cash()}


def watch_entry(cache: PriceCache, ticker: str) -> dict:
    u = cache.get(ticker)
    if u is None:
        return {
            "ticker": ticker,
            "price": None,
            "previous_price": None,
            "open_price": None,
            "change_percent": None,
            "direction": None,
        }
    d = u.to_dict()
    return {k: d[k] for k in
            ("ticker", "price", "previous_price", "open_price", "change_percent", "direction")}


def watchlist(cache: PriceCache) -> list[dict]:
    return [watch_entry(cache, t) for t in db.get_watchlist()]


async def add_watch(cache: PriceCache, market: MarketDataSource, ticker: str) -> dict:
    """Add a ticker to the watchlist and start streaming it.

    Raises ValueError("Unknown ticker") or ValueError("Already in watchlist").
    """
    ticker = normalize(ticker)
    if not ticker:
        raise ValueError("Unknown ticker")
    if ticker in db.get_watchlist():
        raise ValueError("Already in watchlist")
    if not await market.add_ticker(ticker):
        raise ValueError("Unknown ticker")
    if not db.add_to_watchlist(ticker):
        raise ValueError("Already in watchlist")
    return watch_entry(cache, ticker)


def remove_watch(cache: PriceCache, market: MarketDataSource, ticker: str) -> None:
    """Remove a ticker from the watchlist. Raises KeyError if absent.

    The ticker keeps streaming while a position is held in it.
    """
    ticker = normalize(ticker)
    if not db.remove_from_watchlist(ticker):
        raise KeyError(ticker)
    if db.get_position(ticker) is None:
        market.remove_ticker(ticker)
