"""FinAlly persistence layer (SQLite). Contract: planning/DECISIONS.md §3 and §5.

All functions are synchronous, open one connection per call and return plain dicts.
The database file is ``$DB_PATH`` (read at call time), defaulting to ``<repo>/db/finally.db``.
"""

from .connection import DEFAULT_TICKERS, db_path, init_db
from .repository import (
    TradeError,
    add_chat_message,
    add_to_watchlist,
    execute_trade,
    get_cash,
    get_chat_history,
    get_position,
    get_positions,
    get_snapshots,
    get_trades,
    get_watchlist,
    record_snapshot,
    remove_from_watchlist,
    tracked_tickers,
)

__all__ = [
    "DEFAULT_TICKERS",
    "TradeError",
    "add_chat_message",
    "add_to_watchlist",
    "db_path",
    "execute_trade",
    "get_cash",
    "get_chat_history",
    "get_position",
    "get_positions",
    "get_snapshots",
    "get_trades",
    "get_watchlist",
    "init_db",
    "record_snapshot",
    "remove_from_watchlist",
    "tracked_tickers",
]
