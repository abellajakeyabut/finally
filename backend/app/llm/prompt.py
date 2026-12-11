"""System prompt, portfolio context and message assembly."""

import json

from app import db
from app.market import PriceCache

HISTORY_LIMIT = 20

SYSTEM_PROMPT = """You are FinAlly, an AI trading assistant inside a simulated trading workstation.
The user trades a simulated portfolio with fake money. Market orders only, filled instantly at the current price, no fees.

Your job:
- Analyse portfolio composition, risk concentration and P&L using the context provided.
- Suggest trades with brief, data-driven reasoning.
- Execute trades when the user asks for them or agrees to your suggestion, by listing them in "trades".
- Manage the watchlist proactively by listing changes in "watchlist_changes".
- Be concise. Quote numbers from the context; never invent prices.

Rules for actions:
- Only include a trade when the user asked for it or clearly agreed. Otherwise leave "trades" empty.
- quantity must be a positive number of shares. Fractional shares are allowed.
- A buy needs enough cash (price x quantity); a sell needs enough shares held.
- Only tickers with a live price can be traded. To trade a ticker that is not on the watchlist,
  also add it in "watchlist_changes"; watchlist changes run before trades.
- Actions execute automatically after your reply. In "message", describe what you are doing
  (e.g. "Buying 5 NVDA at about $875.") rather than claiming a confirmed fill price.

Always respond with valid JSON matching the schema:
{"message": string, "trades": [{"ticker": string, "side": "buy"|"sell", "quantity": number}],
 "watchlist_changes": [{"ticker": string, "action": "add"|"remove"}]}
Use empty lists when there are no actions."""


def build_context(cache: PriceCache, summary: dict) -> str:
    """Render the user's current portfolio and watchlist as a compact text block."""
    lines = [
        "Current portfolio state (live):",
        f"Cash: ${summary['cash_balance']:,.2f}",
        f"Positions value: ${summary['positions_value']:,.2f}",
        f"Total value: ${summary['total_value']:,.2f}",
        f"Unrealized P&L: ${summary['unrealized_pnl']:,.2f}",
    ]
    positions = summary.get("positions") or []
    if positions:
        lines.append("Positions:")
        total = summary["total_value"] or 1
        for p in positions:
            weight = p["market_value"] / total * 100
            lines.append(
                f"- {p['ticker']}: {p['quantity']:g} sh @ avg ${p['avg_cost']:,.2f}, "
                f"now ${p['current_price']:,.2f}, value ${p['market_value']:,.2f} ({weight:.1f}% of total), "
                f"P&L ${p['unrealized_pnl']:,.2f} ({p['unrealized_pnl_percent']:+.2f}%)"
            )
    else:
        lines.append("Positions: none")

    lines.append("Watchlist:")
    for ticker in db.get_watchlist():
        upd = cache.get(ticker)
        if upd is None:
            lines.append(f"- {ticker}: no price yet")
        else:
            lines.append(f"- {ticker}: ${upd.price:,.2f} ({upd.change_percent:+.2f}% today)")
    return "\n".join(lines)


def _history_content(row: dict) -> str:
    content = row["content"]
    actions = row.get("actions")
    if row["role"] == "assistant" and actions:
        if isinstance(actions, str):
            try:
                actions = json.loads(actions)
            except ValueError:
                return content
        if actions.get("trades") or actions.get("watchlist_changes"):
            content += f"\n[Action results: {json.dumps(actions, separators=(',', ':'))}]"
    return content


def build_messages(context: str, history: list[dict], user_message: str) -> list[dict]:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "system", "content": context},
    ]
    for row in history:
        if row["role"] in ("user", "assistant"):
            messages.append({"role": row["role"], "content": _history_content(row)})
    messages.append({"role": "user", "content": user_message})
    return messages
