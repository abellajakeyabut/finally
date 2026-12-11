import sqlite3

import pytest

from app import db
from app.db.connection import DEFAULT_DB_PATH


def _count(path, table):
    with sqlite3.connect(path) as conn:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


# --- init and seeding -------------------------------------------------------


def test_default_path_is_repo_db_dir():
    assert DEFAULT_DB_PATH.name == "finally.db"
    assert DEFAULT_DB_PATH.parent.name == "db"
    assert (DEFAULT_DB_PATH.parent.parent / "backend").is_dir()


def test_db_path_read_at_call_time(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "a.db"))
    assert db.db_path() == tmp_path / "a.db"
    monkeypatch.setenv("DB_PATH", str(tmp_path / "b.db"))
    assert db.db_path() == tmp_path / "b.db"


def test_init_creates_file_and_tables(db_file):
    assert db_file.exists()
    with sqlite3.connect(db_file) as conn:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    assert {"users_profile", "watchlist", "positions", "trades",
            "portfolio_snapshots", "chat_messages"} <= names
    assert mode == "wal"


def test_user_id_columns_present(db_file):
    with sqlite3.connect(db_file) as conn:
        for table in ("watchlist", "positions", "trades", "portfolio_snapshots", "chat_messages"):
            cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
            assert "user_id" in cols, table


def test_seed_defaults(db_file):
    assert db.get_cash() == 10000.0
    assert db.get_watchlist() == ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA",
                                  "NVDA", "META", "JPM", "V", "NFLX"]
    assert db.get_positions() == []
    assert db.get_trades() == []
    assert db.get_snapshots() == []
    assert db.get_chat_history() == []


def test_init_is_idempotent(db_file):
    db.execute_trade("AAPL", "buy", 2, 100.0)
    db.add_to_watchlist("PYPL")
    db.init_db()
    db.init_db()
    assert _count(db_file, "users_profile") == 1
    assert _count(db_file, "watchlist") == 11
    assert db.get_cash() == pytest.approx(9800.0)
    assert db.get_position("AAPL")["quantity"] == 2


def test_init_does_not_reseed_partially_removed_watchlist(db_file):
    db.remove_from_watchlist("AAPL")
    db.init_db()
    assert "AAPL" not in db.get_watchlist()
    assert len(db.get_watchlist()) == 9


def test_emptied_watchlist_not_reseeded_on_restart(db_file):
    for t in list(db.get_watchlist()):
        assert db.remove_from_watchlist(t)
    assert db.get_watchlist() == []
    db.init_db()
    assert db.get_watchlist() == []
    assert _count(db_file, "users_profile") == 1


def test_get_cash_unknown_user(db_file):
    assert db.get_cash("nobody") == 0.0


# --- watchlist --------------------------------------------------------------


def test_watchlist_add_remove_and_dupes(db_file):
    assert db.add_to_watchlist("PYPL") is True
    assert db.add_to_watchlist("PYPL") is False
    assert db.add_to_watchlist(" pypl ") is False
    assert db.get_watchlist()[-1] == "PYPL"
    assert db.get_watchlist().count("PYPL") == 1
    assert db.remove_from_watchlist("pypl") is True
    assert db.remove_from_watchlist("PYPL") is False
    assert "PYPL" not in db.get_watchlist()


def test_watchlist_order_is_insertion_order(db_file):
    for t in ("ZZZ", "AAA", "MMM"):
        db.add_to_watchlist(t)
    assert db.get_watchlist()[-3:] == ["ZZZ", "AAA", "MMM"]


def test_watchlist_is_per_user(db_file):
    assert db.add_to_watchlist("AAPL", user_id="other") is True
    assert db.get_watchlist("other") == ["AAPL"]
    assert len(db.get_watchlist()) == 10


# --- trades -----------------------------------------------------------------


def test_buy_creates_position_and_debits_cash(db_file):
    trade = db.execute_trade("aapl", "buy", 10, 191.5)
    assert set(trade) == {"id", "ticker", "side", "quantity", "price", "executed_at"}
    assert trade["ticker"] == "AAPL" and trade["side"] == "buy"
    assert trade["quantity"] == 10 and trade["price"] == 191.5
    assert db.get_cash() == pytest.approx(10000 - 1915.0)
    pos = db.get_position("AAPL")
    assert pos["quantity"] == 10 and pos["avg_cost"] == 191.5
    assert set(pos) == {"ticker", "quantity", "avg_cost", "updated_at"}
    assert db.get_trades()[0]["id"] == trade["id"]


def test_buy_weighted_average_cost(db_file):
    db.execute_trade("AAPL", "buy", 10, 100.0)
    db.execute_trade("AAPL", "buy", 30, 200.0)
    pos = db.get_position("AAPL")
    assert pos["quantity"] == 40
    assert pos["avg_cost"] == pytest.approx((10 * 100 + 30 * 200) / 40)
    assert db.get_cash() == pytest.approx(10000 - 1000 - 6000)


def test_sell_keeps_avg_cost_and_credits_cash(db_file):
    db.execute_trade("AAPL", "buy", 10, 100.0)
    db.execute_trade("AAPL", "sell", 4, 150.0)
    pos = db.get_position("AAPL")
    assert pos["quantity"] == 6
    assert pos["avg_cost"] == 100.0
    assert db.get_cash() == pytest.approx(10000 - 1000 + 600)


def test_sell_at_a_loss(db_file):
    db.execute_trade("AAPL", "buy", 10, 100.0)
    db.execute_trade("AAPL", "sell", 10, 80.0)
    assert db.get_position("AAPL") is None
    assert db.get_cash() == pytest.approx(10000 - 200)


def test_full_sell_deletes_position(db_file):
    db.execute_trade("TSLA", "buy", 3, 250.0)
    db.execute_trade("TSLA", "sell", 3, 260.0)
    assert db.get_position("TSLA") is None
    assert db.get_positions() == []
    assert _count(db_file, "positions") == 0


def test_fractional_shares_and_rounding(db_file):
    t = db.execute_trade("NVDA", "buy", 0.123456, 100.0)
    assert t["quantity"] == 0.1235
    assert db.get_position("NVDA")["quantity"] == pytest.approx(0.1235)
    assert db.get_cash() == pytest.approx(10000 - 12.35)
    db.execute_trade("NVDA", "buy", 0.1, 100.0)
    db.execute_trade("NVDA", "sell", 0.2235, 110.0)
    assert db.get_position("NVDA") is None


def test_fractional_float_drift_full_sell(db_file):
    for _ in range(3):
        db.execute_trade("V", "buy", 0.1, 250.0)
    db.execute_trade("V", "sell", 0.3, 250.0)  # 0.1+0.1+0.1 != 0.3 in floats
    assert db.get_position("V") is None
    assert db.get_cash() == pytest.approx(10000.0)


def test_buy_exact_cash_allowed(db_file):
    db.execute_trade("AAPL", "buy", 100, 100.0)
    assert db.get_cash() == 0.0


@pytest.mark.parametrize("qty", [0, -1, 0.00001, float("nan")])
def test_quantity_must_be_positive(db_file, qty):
    with pytest.raises(db.TradeError) as err:
        db.execute_trade("AAPL", "buy", qty, 100.0)
    assert str(err.value) == "Quantity must be greater than 0"


def test_invalid_side(db_file):
    with pytest.raises(db.TradeError):
        db.execute_trade("AAPL", "hold", 1, 100.0)


def test_missing_price(db_file):
    with pytest.raises(db.TradeError) as err:
        db.execute_trade("pypl", "buy", 1, 0)
    assert str(err.value) == "No price available for PYPL. Add it to the watchlist first."


def test_insufficient_cash_message_and_no_side_effects(db_file):
    with pytest.raises(db.TradeError) as err:
        db.execute_trade("AAPL", "buy", 100, 191.5)
    assert str(err.value) == "Insufficient cash: need $19150.00, have $10000.00"
    assert db.get_cash() == 10000.0
    assert db.get_positions() == []
    assert db.get_trades() == []


def test_insufficient_shares_none_held(db_file):
    with pytest.raises(db.TradeError) as err:
        db.execute_trade("TSLA", "sell", 100, 250.0)
    assert str(err.value) == "Insufficient shares: you hold 0 TSLA"
    assert db.get_cash() == 10000.0
    assert db.get_trades() == []


def test_insufficient_shares_partial_holding(db_file):
    db.execute_trade("AAPL", "buy", 2.5, 100.0)
    with pytest.raises(db.TradeError) as err:
        db.execute_trade("AAPL", "sell", 3, 100.0)
    assert str(err.value) == "Insufficient shares: you hold 2.5 AAPL"
    assert db.get_position("AAPL")["quantity"] == 2.5
    assert len(db.get_trades()) == 1


def test_trade_error_has_message(db_file):
    err = db.TradeError("boom")
    assert err.message == "boom" and str(err) == "boom"


def test_trades_log_newest_first_and_limit(db_file):
    db.execute_trade("AAPL", "buy", 1, 100.0)
    db.execute_trade("MSFT", "buy", 1, 100.0)
    db.execute_trade("AAPL", "sell", 1, 100.0)
    trades = db.get_trades()
    assert [(t["ticker"], t["side"]) for t in trades] == [
        ("AAPL", "sell"), ("MSFT", "buy"), ("AAPL", "buy")]
    assert len(db.get_trades(limit=2)) == 2


def test_positions_sorted_by_ticker(db_file):
    db.execute_trade("MSFT", "buy", 1, 100.0)
    db.execute_trade("AAPL", "buy", 1, 100.0)
    assert [p["ticker"] for p in db.get_positions()] == ["AAPL", "MSFT"]


def test_trade_rollback_on_db_failure(db_file, monkeypatch):
    """A failure mid-transaction leaves cash and positions untouched."""
    import app.db.repository as repo

    real_new_id = repo.new_id
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] == 2:  # the trade row id, after cash + position writes
            raise RuntimeError("disk on fire")
        return real_new_id()

    monkeypatch.setattr(repo, "new_id", flaky)
    with pytest.raises(RuntimeError):
        db.execute_trade("AAPL", "buy", 1, 100.0)
    assert db.get_cash() == 10000.0
    assert db.get_positions() == []
    assert db.get_trades() == []


# --- tracked tickers --------------------------------------------------------


def test_tracked_tickers_union(db_file):
    db.add_to_watchlist("PYPL")
    db.execute_trade("AAPL", "buy", 1, 100.0)
    db.execute_trade("COIN", "buy", 1, 100.0)  # held but not watched
    db.remove_from_watchlist("AAPL")  # watched removed but still held
    tracked = db.tracked_tickers()
    assert len(tracked) == len(set(tracked))
    assert {"PYPL", "AAPL", "COIN", "MSFT"} <= set(tracked)
    assert len(tracked) == 12
    db.execute_trade("AAPL", "sell", 1, 100.0)
    assert "AAPL" not in db.tracked_tickers()


# --- snapshots --------------------------------------------------------------


def test_snapshots_oldest_first_and_limit(db_file):
    for v in range(5):
        db.record_snapshot(10000.0 + v)
    snaps = db.get_snapshots()
    assert [s["total_value"] for s in snaps] == [10000.0, 10001.0, 10002.0, 10003.0, 10004.0]
    assert set(snaps[0]) == {"total_value", "recorded_at"}
    last3 = db.get_snapshots(limit=3)
    assert [s["total_value"] for s in last3] == [10002.0, 10003.0, 10004.0]


def test_snapshots_per_user(db_file):
    db.record_snapshot(1.0, user_id="other")
    assert db.get_snapshots() == []
    assert len(db.get_snapshots(user_id="other")) == 1


# --- chat -------------------------------------------------------------------


def test_chat_round_trip_and_ordering(db_file):
    actions = {
        "watchlist_changes": [{"ticker": "PYPL", "action": "add", "status": "executed"}],
        "trades": [{"ticker": "TSLA", "side": "sell", "quantity": 100,
                    "status": "failed", "error": "Insufficient shares: you hold 0 TSLA"}],
    }
    u = db.add_chat_message("user", "sell 100 TSLA")
    a = db.add_chat_message("assistant", "Couldn't do that.", actions=actions)
    assert u["actions"] is None and a["actions"] == actions
    assert set(u) == {"id", "role", "content", "actions", "created_at"}
    history = db.get_chat_history()
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[0]["actions"] is None
    assert history[1]["actions"] == actions
    assert history[1]["id"] == a["id"]


def test_chat_list_actions_round_trip(db_file):
    db.add_chat_message("assistant", "x", actions=[{"a": 1}])
    assert db.get_chat_history()[0]["actions"] == [{"a": 1}]


def test_chat_history_limit_returns_most_recent_oldest_first(db_file):
    for i in range(25):
        db.add_chat_message("user" if i % 2 == 0 else "assistant", f"m{i}")
    history = db.get_chat_history()
    assert len(history) == 20
    assert [m["content"] for m in history] == [f"m{i}" for i in range(5, 25)]
    assert [m["content"] for m in db.get_chat_history(limit=3)] == ["m22", "m23", "m24"]


def test_chat_invalid_role(db_file):
    with pytest.raises(ValueError):
        db.add_chat_message("system", "nope")
