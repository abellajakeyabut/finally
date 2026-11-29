import sqlite3

import pytest

from app.market import PriceCache, release_if_untracked, tracked_tickers
from app.market.simulator import SimulatorDataSource


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.executescript("""
        CREATE TABLE watchlist (user_id TEXT, ticker TEXT);
        CREATE TABLE positions (user_id TEXT, ticker TEXT, quantity REAL);
    """)
    return c


def test_tracked_is_union_sorted_and_ignores_zero_positions(conn):
    conn.executemany("INSERT INTO watchlist VALUES ('default', ?)", [("MSFT",), ("AAPL",)])
    conn.executemany("INSERT INTO positions VALUES ('default', ?, ?)",
                     [("AAPL", 5), ("TSLA", 2), ("NFLX", 0)])
    conn.execute("INSERT INTO watchlist VALUES ('other', 'ZZZ')")
    assert tracked_tickers(conn) == ["AAPL", "MSFT", "TSLA"]


async def test_release_if_untracked(conn):
    market = SimulatorDataSource(PriceCache())
    await market.start(["AAPL", "TSLA", "MSFT"])
    conn.execute("INSERT INTO watchlist VALUES ('default', 'AAPL')")
    conn.execute("INSERT INTO positions VALUES ('default', 'TSLA', 3)")

    assert release_if_untracked(market, conn, "AAPL") is False     # watched
    assert release_if_untracked(market, conn, "TSLA") is False     # held
    assert release_if_untracked(market, conn, "MSFT") is True      # neither
    assert market.tickers == {"AAPL", "TSLA"}
    assert "MSFT" not in market.cache
    await market.stop()
