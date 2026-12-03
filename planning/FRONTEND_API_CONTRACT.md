# Frontend ↔ Backend API Contract

The shapes the frontend (`frontend/`) expects from each endpoint in PLAN.md §8.
Backend endpoints should return these. Errors use FastAPI's default
`{"detail": "<human-readable message>"}` with a 4xx status. The frontend shows
`detail` verbatim, so write it for the user (e.g. `"Insufficient cash: need $1,900.00, have $1,200.00"`).

Status: `GET /api/stream/prices` and `GET /api/health` exist. Everything else
below is **not implemented yet**. Until it is, the UI still runs: the watchlist
falls back to the streamed tickers, and the portfolio panels show
"unavailable" messages.

## Decisions this contract makes (resolving PLAN.md §13)

- **Live totals are computed on the frontend** (§13 #13): header total value,
  P&L, heatmap and positions table use `positions × latest SSE price`. The
  frontend only refetches `/api/portfolio` after a trade or chat action, and
  every 30 s.
- **"% change" in the positions table** is unrealized P&L % against `avg_cost` (§13 #11).
- **Chat returns per-action results** next to the message (§13 #3), with one LLM call.
- **Daily change %** uses `open_price` from the SSE payload (already implemented).

## `GET /api/stream/prices` (exists)

SSE. Each `data:` frame is a JSON **array** of quotes (`PriceUpdate.to_dict()`):

```json
[{"ticker":"AAPL","price":190.12,"previous_price":190.05,"open_price":190.0,
  "change":0.12,"change_percent":0.06,"direction":"up","timestamp":1795944429.448}]
```

The stream must carry every ticker on the watchlist **and** every held position,
so positions can always be valued (§13 #7).

## `GET /api/watchlist`

```json
[{"ticker": "AAPL", "price": 190.12}, {"ticker": "GOOGL", "price": null}]
```

An array in display order (oldest first). Only `ticker` is required; the frontend
takes prices from the SSE stream. (It also accepts `["AAPL", ...]` or `{"watchlist": [...]}`.)

## `POST /api/watchlist`

Body `{"ticker": "PYPL"}`. The frontend upper-cases the ticker and checks it against
`^[A-Z]{1,5}(\.[A-Z]{1,2})?$` before sending.
Success: `201` with any body. The frontend refetches the watchlist afterwards.
Errors: `400` invalid or unknown ticker, `409` already on the watchlist.

## `DELETE /api/watchlist/{ticker}`

Success: `200` or `204`. Error: `404` if the ticker isn't on the watchlist.

## `GET /api/portfolio`

```json
{
  "cash_balance": 2350.5,
  "positions": [
    {"ticker": "AAPL", "quantity": 15, "avg_cost": 182.10, "current_price": 190.12}
  ],
  "total_value": 5202.30
}
```

Required: `cash_balance`, `positions[].ticker|quantity|avg_cost`.
`current_price` is optional; it is only a fallback when the stream has no quote
for the ticker. Other fields (market value, P&L) may be included but the
frontend recomputes them live.

## `POST /api/portfolio/trade`

Body `{"ticker": "AAPL", "quantity": 3, "side": "buy" | "sell"}`. Quantity is
fractional, and the frontend sends only values > 0.
Success: `200` with at least the fill price:

```json
{"ticker": "AAPL", "side": "buy", "quantity": 3, "price": 190.12}
```

Errors: `400` with `detail`, e.g. insufficient cash, insufficient shares, no price for ticker.

## `GET /api/portfolio/history`

```json
[{"total_value": 10000.0, "recorded_at": "2026-11-29T17:00:00Z"}]
```

Ascending or unsorted (the frontend sorts). `recorded_at` must parse with
`Date.parse` (ISO 8601 with a timezone). Record one snapshot at startup so the
chart isn't empty on first launch (§13 #18).

## `POST /api/chat`

Body `{"message": "Buy 2 META"}`. Response:

```json
{
  "message": "Bought 2 META. Your portfolio is now 70% tech.",
  "trades": [
    {"ticker": "META", "side": "buy", "quantity": 2, "status": "executed", "price": 541.20},
    {"ticker": "NFLX", "side": "sell", "quantity": 3, "status": "failed", "error": "You don't hold any NFLX"}
  ],
  "watchlist_changes": [
    {"ticker": "PYPL", "action": "add", "status": "executed"}
  ]
}
```

`trades` and `watchlist_changes` may be empty or omitted. An action counts as
failed if `status == "failed"` or `error` is non-empty. On an LLM failure return
`502`/`503` with `detail`. The frontend shows a generic apology with the detail
in the chat.
