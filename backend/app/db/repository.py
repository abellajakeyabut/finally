"""Repository functions: every SQL query in the app lives here (DECISIONS.md §3)."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from .connection import DEFAULT_USER, connect, new_id, now_iso, transaction

QTY_DECIMALS = 4
EPSILON = 1e-9


class TradeError(Exception):
    """A trade failed validation. ``str(err)`` is the user-facing message."""

    @property
    def message(self) -> str:
        return str(self.args[0]) if self.args else ""


def _norm(ticker: str) -> str:
    return ticker.strip().upper()


def _fmt_qty(q: float) -> str:
    text = f"{round(q, QTY_DECIMALS):.{QTY_DECIMALS}f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


# --- cash -----------------------------------------------------------------


def get_cash(user_id: str = DEFAULT_USER) -> float:
    with connect() as conn:
        row = conn.execute("SELECT cash_balance FROM users_profile WHERE id = ?", (user_id,)).fetchone()
    return float(row["cash_balance"]) if row else 0.0


# --- watchlist ------------------------------------------------------------


def get_watchlist(user_id: str = DEFAULT_USER) -> list[str]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT ticker FROM watchlist WHERE user_id = ? ORDER BY rowid", (user_id,)
        ).fetchall()
    return [r["ticker"] for r in rows]


def add_to_watchlist(ticker: str, user_id: str = DEFAULT_USER) -> bool:
    with connect() as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO watchlist (id, user_id, ticker, added_at) VALUES (?, ?, ?, ?)",
            (new_id(), user_id, _norm(ticker), now_iso()),
        )
        return cur.rowcount == 1


def remove_from_watchlist(ticker: str, user_id: str = DEFAULT_USER) -> bool:
    with connect() as conn:
        cur = conn.execute(
            "DELETE FROM watchlist WHERE user_id = ? AND ticker = ?", (user_id, _norm(ticker))
        )
        return cur.rowcount > 0


# --- positions ------------------------------------------------------------


def _position_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "ticker": row["ticker"],
        "quantity": row["quantity"],
        "avg_cost": row["avg_cost"],
        "updated_at": row["updated_at"],
    }


def get_positions(user_id: str = DEFAULT_USER) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT ticker, quantity, avg_cost, updated_at FROM positions "
            "WHERE user_id = ? ORDER BY ticker",
            (user_id,),
        ).fetchall()
    return [_position_dict(r) for r in rows]


def get_position(ticker: str, user_id: str = DEFAULT_USER) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT ticker, quantity, avg_cost, updated_at FROM positions "
            "WHERE user_id = ? AND ticker = ?",
            (user_id, _norm(ticker)),
        ).fetchone()
    return _position_dict(row) if row else None


def tracked_tickers(user_id: str = DEFAULT_USER) -> list[str]:
    """Watchlist tickers (in order added) followed by held tickers not on the watchlist."""
    tickers = get_watchlist(user_id)
    seen = set(tickers)
    for pos in get_positions(user_id):
        if pos["ticker"] not in seen:
            tickers.append(pos["ticker"])
            seen.add(pos["ticker"])
    return tickers


# --- trades ---------------------------------------------------------------


def execute_trade(
    ticker: str, side: str, quantity: float, price: float, user_id: str = DEFAULT_USER
) -> dict:
    """Validate and apply a market order in ONE transaction (DECISIONS.md §5)."""
    ticker = _norm(ticker)
    side = (side or "").strip().lower()
    if side not in ("buy", "sell"):
        raise TradeError("Side must be 'buy' or 'sell'")
    try:
        qty = round(float(quantity), QTY_DECIMALS)
        price = float(price)
    except (TypeError, ValueError):
        raise TradeError("Quantity must be greater than 0") from None
    if not qty > 0:  # also rejects NaN
        raise TradeError("Quantity must be greater than 0")
    if not price > 0:
        raise TradeError(f"No price available for {ticker}. Add it to the watchlist first.")

    ts = now_iso()
    with transaction() as conn:
        user = conn.execute(
            "SELECT cash_balance FROM users_profile WHERE id = ?", (user_id,)
        ).fetchone()
        if user is None:
            raise TradeError(f"Unknown user: {user_id}")
        cash = float(user["cash_balance"])
        pos = conn.execute(
            "SELECT quantity, avg_cost FROM positions WHERE user_id = ? AND ticker = ?",
            (user_id, ticker),
        ).fetchone()
        held = float(pos["quantity"]) if pos else 0.0
        avg = float(pos["avg_cost"]) if pos else 0.0
        amount = qty * price

        if side == "buy":
            if amount > cash + EPSILON:
                raise TradeError(f"Insufficient cash: need ${amount:.2f}, have ${cash:.2f}")
            new_cash = cash - amount
            new_qty = round(held + qty, QTY_DECIMALS)
            new_avg = (held * avg + qty * price) / (held + qty)
        else:
            if qty > held + EPSILON:
                raise TradeError(f"Insufficient shares: you hold {_fmt_qty(held)} {ticker}")
            new_cash = cash + amount
            new_qty = round(held - qty, QTY_DECIMALS)
            new_avg = avg

        if abs(new_cash) < EPSILON:
            new_cash = 0.0
        conn.execute("UPDATE users_profile SET cash_balance = ? WHERE id = ?", (new_cash, user_id))

        if new_qty < EPSILON:
            conn.execute("DELETE FROM positions WHERE user_id = ? AND ticker = ?", (user_id, ticker))
        elif pos:
            conn.execute(
                "UPDATE positions SET quantity = ?, avg_cost = ?, updated_at = ? "
                "WHERE user_id = ? AND ticker = ?",
                (new_qty, new_avg, ts, user_id, ticker),
            )
        else:
            conn.execute(
                "INSERT INTO positions (id, user_id, ticker, quantity, avg_cost, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (new_id(), user_id, ticker, new_qty, new_avg, ts),
            )

        trade = {
            "id": new_id(),
            "ticker": ticker,
            "side": side,
            "quantity": qty,
            "price": price,
            "executed_at": ts,
        }
        conn.execute(
            "INSERT INTO trades (id, user_id, ticker, side, quantity, price, executed_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (trade["id"], user_id, ticker, side, qty, price, ts),
        )
    return trade


def get_trades(limit: int = 100, user_id: str = DEFAULT_USER) -> list[dict]:
    """Most recent trades first."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, ticker, side, quantity, price, executed_at FROM trades "
            "WHERE user_id = ? ORDER BY rowid DESC LIMIT ?",
            (user_id, int(limit)),
        ).fetchall()
    return [dict(r) for r in rows]


# --- snapshots ------------------------------------------------------------


def record_snapshot(total_value: float, user_id: str = DEFAULT_USER) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO portfolio_snapshots (id, user_id, total_value, recorded_at) "
            "VALUES (?, ?, ?, ?)",
            (new_id(), user_id, float(total_value), now_iso()),
        )


def get_snapshots(limit: int = 2000, user_id: str = DEFAULT_USER) -> list[dict]:
    """The most recent ``limit`` snapshots, oldest first."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT total_value, recorded_at FROM ("
            "  SELECT rowid AS rid, total_value, recorded_at FROM portfolio_snapshots"
            "  WHERE user_id = ? ORDER BY rowid DESC LIMIT ?"
            ") ORDER BY rid",
            (user_id, int(limit)),
        ).fetchall()
    return [dict(r) for r in rows]


# --- chat -----------------------------------------------------------------


def _chat_dict(row: sqlite3.Row) -> dict[str, Any]:
    actions = row["actions"]
    return {
        "id": row["id"],
        "role": row["role"],
        "content": row["content"],
        "actions": json.loads(actions) if actions is not None else None,
        "created_at": row["created_at"],
    }


def add_chat_message(
    role: str, content: str, actions: dict | list | None = None, user_id: str = DEFAULT_USER
) -> dict:
    if role not in ("user", "assistant"):
        raise ValueError(f"Invalid chat role: {role!r}")
    msg_id, ts = new_id(), now_iso()
    actions_json = json.dumps(actions) if actions is not None else None
    with connect() as conn:
        conn.execute(
            "INSERT INTO chat_messages (id, user_id, role, content, actions, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (msg_id, user_id, role, content, actions_json, ts),
        )
    return {"id": msg_id, "role": role, "content": content, "actions": actions, "created_at": ts}


def get_chat_history(limit: int = 20, user_id: str = DEFAULT_USER) -> list[dict]:
    """The most recent ``limit`` messages, oldest first."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, role, content, actions, created_at FROM ("
            "  SELECT rowid AS rid, * FROM chat_messages WHERE user_id = ?"
            "  ORDER BY rowid DESC LIMIT ?"
            ") ORDER BY rid",
            (user_id, int(limit)),
        ).fetchall()
    return [_chat_dict(r) for r in rows]
