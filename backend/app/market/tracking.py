from __future__ import annotations

import sqlite3

from .source import MarketDataSource

DEFAULT_USER = "default"


def tracked_tickers(conn: sqlite3.Connection, user_id: str = DEFAULT_USER) -> list[str]:
    rows = conn.execute(
        """
        SELECT ticker FROM watchlist WHERE user_id = ?
        UNION
        SELECT ticker FROM positions WHERE user_id = ? AND quantity > 0
        ORDER BY ticker
        """,
        (user_id, user_id),
    ).fetchall()
    return [r[0] for r in rows]


def release_if_untracked(
    market: MarketDataSource, conn: sqlite3.Connection, ticker: str, user_id: str = DEFAULT_USER
) -> bool:
    """Stop streaming `ticker` if it is in neither the watchlist nor positions.
    Call after a watchlist DELETE and after a sell that closes a position.
    Returns True if the ticker was released."""
    still_needed = conn.execute(
        """
        SELECT 1 FROM watchlist WHERE user_id = ? AND ticker = ?
        UNION ALL
        SELECT 1 FROM positions WHERE user_id = ? AND ticker = ? AND quantity > 0
        LIMIT 1
        """,
        (user_id, ticker, user_id, ticker),
    ).fetchone()
    if still_needed:
        return False
    market.remove_ticker(ticker)
    return True
