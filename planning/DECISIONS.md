# FinAlly: Build Decisions and Team Contract

**Every team member reads this document before writing code.** It resolves the open questions in PLAN.md section 13 and fixes the contracts between team members. When this document and PLAN.md disagree, this document wins. If you need to change a contract here, message the owners it affects first, then update this file.

Owner decisions are marked **(owner)**. Everything else is the team lead's call.

---

## 1. Resolved questions (PLAN.md section 13)

| # | Decision |
|---|---|
| 1 | **Bind mount (owner).** `-v "$(pwd)/db:/app/db"`. The top-level `db/` directory stays, with a `.gitkeep`; `db/*.db` is gitignored. |
| 2 | **Recharts for every chart (owner):** sparklines (`LineChart`, no axes), the main price chart, the P&L chart and the heatmap (`Treemap`). Use no other chart library. |
| 3 | **One LLM call per chat message.** The backend runs the actions and returns a result for each one (executed or failed, plus the error) next to the message. There is no second LLM call. |
| 4 | `OPENROUTER_API_KEY` is required unless `LLM_MOCK=true`. |
| 5 | **The database is initialised at startup** in the FastAPI lifespan handler, before the market source starts. |
| 6 | Daily change % uses `open_price` from `PriceUpdate` (session start in the simulator, previous close in Massive). This is already built. |
| 7 | The market source tracks the **union of watchlist and position tickers**. Removing a held ticker from the watchlist removes the row but keeps it streaming. It stops only when it is in neither. |
| 8 | A trade on a ticker with no cached price returns **400** `"No price available for {T}. Add it to the watchlist first."`. For the LLM, watchlist changes run **before** trades, so "add PYPL and buy 5" works. |
| 9 | Unknown tickers: the simulator accepts any symbol matching its regex (`seed_for` gives a price); Massive returns False for unknown ones. Either way the route returns 400 `"Unknown ticker"`. This is already built. |
| 10 | Trade rules are in section 5. |
| 11 | The positions table's `%` is unrealised P&L % against `avg_cost`. |
| 12 | **One batched SSE event per tick**, sent only when the cache changed. This is already built (MARKET_INTERFACE.md §9). |
| 13 | **The frontend computes live totals** from the positions in `/api/portfolio` and SSE prices. It refetches `/api/portfolio` after every trade or chat response. |
| 14 | API shapes are in section 4. Errors use the FastAPI default, `{"detail": "..."}`: 400 for validation, 404 for not found, 502 for an LLM upstream failure. |
| 15 | The chat context includes the **last 20** messages. |
| 16 | LLM failure (timeout, API error, invalid JSON): the route returns 502 `{"detail": "The AI assistant is unavailable right now. Please try again."}`. The user message is still stored; no assistant row is written. The UI shows the detail inline as an error bubble. |
| 17 | Mock LLM rules are in section 6. |
| 18 | Empty states: the heatmap and positions table show "No positions yet". A **snapshot is recorded at startup**, so the P&L chart always has at least one point. |
| 19 | Roles and ownership are in section 2. |
| 20 | Phases are in section 7. |
| 21 | **There is no root `docker-compose.yml`.** Only `test/docker-compose.test.yml`. |
| 22 | **`user_id` columns are kept** (default `"default"`) as PLAN.md specifies. The cost is low. |
| 23 | The simulator is already built. Leave it alone. |
| 24 | Snapshots grow without limit; it is a simulation. `/api/portfolio/history` returns at most the **last 2000** points, oldest first. |
| 25 | **Vite + React + TypeScript (owner)**, not Next.js. The build goes to `frontend/dist/`. |
| 26 | E2E tests assert DOM state (classes, text, `data-testid`), not pixel colours or network-level disconnects. |
| 27 | Only `--env-file .env` for Docker. Locally the backend loads `../.env` with `python-dotenv` if it exists. |
| 28 | Node 24 LTS (Docker build stage). Python 3.12, matching `backend/pyproject.toml`. |
| 29 | Script names stay as in PLAN.md: `start_mac.sh`, `stop_mac.sh`, `start_windows.ps1`, `stop_windows.ps1`. |
| 30 | Massive uses the multi-ticker snapshot endpoint. This is already built. |
| 31 | **This project is governed by PLAN.md and this file**, not by a parent-directory `AGENTS.md`. |

---

## 2. Team, ownership and file boundaries

Only edit files you own. If you need a change in someone else's area, message the owner.

| Role | Owns | Builds |
|---|---|---|
| **database-engineer** | `backend/app/db/`, `backend/tests/db/` | Schema SQL, `init_db()`, seeding, and every SQL query, exposed as the repository functions in section 3 |
| **backend-api-engineer** | `backend/app/main.py`, `backend/app/api/`, `backend/app/portfolio/`, `backend/tests/api/`, `backend/tests/portfolio/`, `backend/pyproject.toml` | FastAPI app, lifespan, all routes except `/api/chat`, SSE, trade service, snapshot task, static file serving |
| **llm-engineer** | `backend/app/llm/`, `backend/tests/llm/` | `/api/chat` router, prompt, LiteLLM/OpenRouter/Cerebras call (use the `cerebras` skill), structured output, mock mode |
| **frontend-engineer** | `frontend/` | Vite React TS app, Tailwind, every UI component, Vitest + React Testing Library unit tests |
| **devops-engineer** | `Dockerfile`, `.dockerignore`, `scripts/`, `.env.example`, `.gitignore`, `db/.gitkeep` | Multi-stage image, start/stop scripts |
| **integration-tester** | `test/` | Playwright E2E suite and `test/docker-compose.test.yml`; runs it and reports bugs to owners |

`backend/app/market/` is finished. Nobody changes it without telling the team lead.

Dependencies: only the backend-api-engineer edits `backend/pyproject.toml` and `uv.lock`. Other backend members message them with the packages they need (llm-engineer: `litellm`, `pydantic`; everyone: `python-dotenv`), or run `uv add` after agreeing it with them.

### Bug reports (integration-tester to owners)
Log every E2E failure in `planning/ISSUES.md` with an id, the failing test, the steps, expected vs actual, and the owner. Then message the owner. The owner fixes it, adds a unit test where it makes sense, marks the entry `fixed`, and replies. The tester re-runs and marks it `verified`.

---

## 3. Database contract (database-engineer to everyone else)

- File path: env `DB_PATH`, defaulting to `<backend dir>/../db/finally.db`. That resolves to `<repo>/db/finally.db` locally and `/app/db/finally.db` in the container.
- The standard library `sqlite3` module. **Synchronous** functions are fine; SQLite calls are sub-millisecond. Open one connection per call with `row_factory = sqlite3.Row` and `PRAGMA foreign_keys=ON`. Use WAL mode.
- Timestamps are ISO 8601 UTC strings (`datetime.now(timezone.utc).isoformat()`). IDs are `uuid4` strings.
- The schema is exactly PLAN.md §7. `init_db()` runs `CREATE TABLE IF NOT EXISTS` and seeds the user and the 10 default watchlist tickers only when the tables are empty. It is idempotent.

`backend/app/db/__init__.py` exports exactly these functions. The return types are plain dicts.

```python
def init_db() -> None
def get_cash(user_id="default") -> float
def get_watchlist(user_id="default") -> list[str]                       # tickers, in order added
def add_to_watchlist(ticker, user_id="default") -> bool                 # False if already present
def remove_from_watchlist(ticker, user_id="default") -> bool            # False if not present
def get_positions(user_id="default") -> list[dict]                      # {ticker, quantity, avg_cost, updated_at}
def get_position(ticker, user_id="default") -> dict | None
def execute_trade(ticker, side, quantity, price, user_id="default") -> dict
    # ONE transaction: validate, update cash, upsert/delete position, append the trade.
    # Raises TradeError(message) on failed validation (see §5). Returns the trade row
    # {id, ticker, side, quantity, price, executed_at}.
def get_trades(limit=100, user_id="default") -> list[dict]
def tracked_tickers(user_id="default") -> list[str]                     # watchlist ∪ position tickers
def record_snapshot(total_value, user_id="default") -> None
def get_snapshots(limit=2000, user_id="default") -> list[dict]          # {total_value, recorded_at}, oldest first
def add_chat_message(role, content, actions=None, user_id="default") -> dict   # actions: dict|list, stored as JSON
def get_chat_history(limit=20, user_id="default") -> list[dict]         # {id, role, content, actions, created_at}, oldest first
class TradeError(Exception)
```

The trade math lives in `execute_trade`, so manual trades and LLM trades share one code path. Tests use a temporary `DB_PATH` (a `tmp_path` fixture).

---

## 4. HTTP API contract (backend to frontend, LLM, tester)

All bodies are JSON. Tickers are normalised with `strip().upper()`. Money appears in responses as returned. The frontend formats it to 2 decimal places.

**GET `/api/health`** → `{"status": "ok"}`

**GET `/api/stream/prices`**: SSE. Each event's `data` is a JSON array of `{ticker, price, previous_price, open_price, timestamp, change_percent, direction}`. See MARKET_INTERFACE.md §9.

**GET `/api/watchlist`** →
```json
[{"ticker": "AAPL", "price": 191.42, "previous_price": 191.3, "open_price": 190.0, "change_percent": 0.75, "direction": "up"}]
```
The price fields are `null` if not yet cached.

**POST `/api/watchlist`** `{"ticker": "PYPL"}` → 201 with the entry above. 400 `"Unknown ticker"`; 400 `"Already in watchlist"`.

**DELETE `/api/watchlist/{ticker}`** → 204. 404 `"Not in watchlist"`. It calls `market.remove_ticker` only if no position is held.

**GET `/api/portfolio`** →
```json
{
  "cash_balance": 8085.0,
  "positions": [
    {"ticker": "AAPL", "quantity": 10, "avg_cost": 191.5, "current_price": 192.0,
     "market_value": 1920.0, "unrealized_pnl": 5.0, "unrealized_pnl_percent": 0.26}
  ],
  "positions_value": 1920.0,
  "total_value": 10005.0,
  "unrealized_pnl": 5.0
}
```
If there is no cached price, `current_price` falls back to `avg_cost`.

**POST `/api/portfolio/trade`** `{"ticker": "AAPL", "quantity": 10, "side": "buy"}` → 200
```json
{"trade": {"id": "...", "ticker": "AAPL", "side": "buy", "quantity": 10, "price": 191.5, "executed_at": "..."},
 "cash_balance": 8085.0}
```
Returns 400 with the `TradeError` message, or 400 for a missing price or bad input. It records a snapshot after every successful trade.

**GET `/api/portfolio/history`** → `[{"total_value": 10000.0, "recorded_at": "..."}]`, oldest first.

**POST `/api/chat`** `{"message": "buy 5 NVDA"}` → 200
```json
{
  "message": "Done — bought 5 NVDA at $875.20.",
  "actions": {
    "watchlist_changes": [{"ticker": "PYPL", "action": "add", "status": "executed"}],
    "trades": [{"ticker": "NVDA", "side": "buy", "quantity": 5, "status": "executed", "price": 875.2},
               {"ticker": "TSLA", "side": "sell", "quantity": 100, "status": "failed", "error": "Insufficient shares: you hold 0 TSLA"}]
  }
}
```
Both lists are always present, possibly empty. **GET `/api/chat/history`** (extra, so the panel can restore itself on reload) returns `get_chat_history(50)`.

### Backend internals that cross owners
The LLM router needs the trade, watchlist and portfolio logic. The backend-api-engineer exposes them from `backend/app/portfolio/service.py`, and the API routes use the same functions:

```python
def portfolio_summary(cache: PriceCache) -> dict                         # the GET /api/portfolio body
def place_trade(cache, ticker, side, quantity) -> dict                   # the trade response body; raises TradeError
async def add_watch(cache, market, ticker) -> dict                       # raises ValueError("Unknown ticker" / "Already in watchlist")
def remove_watch(cache, market, ticker) -> None                          # raises KeyError if absent
```
`main.py` includes `app.llm.router` (an `APIRouter`) owned by the llm-engineer. The cache and source live on `request.app.state.prices` and `request.app.state.market`.

**Static files:** `main.py` mounts `StaticFiles(directory=STATIC_DIR, html=True)` at `/` **after** all API routes, only if the directory exists. `STATIC_DIR` is an env var, defaulting to `<backend dir>/../static`. It is a single-page app with no client routing, so no fallback is needed.

---

## 5. Trade rules

- `quantity > 0`, otherwise `"Quantity must be greater than 0"`. Fractional quantities are allowed and rounded to 4 decimal places. `side` is `buy` or `sell`.
- Fill price is the current cached price. There are no fees.
- Buy: `cost = qty * price`. If `cost > cash + 1e-9` → `"Insufficient cash: need $X, have $Y"`. New `avg_cost = (q*avg + qty*price) / (q + qty)`.
- Sell: if `qty > held + 1e-9` → `"Insufficient shares: you hold N T"`. `avg_cost` stays the same. If the remaining quantity is `< 1e-9`, the position row is deleted.
- Cash is updated in the same transaction. The trade is appended to `trades`.

---

## 6. LLM contract

- Model: `openrouter/openai/gpt-oss-120b`, Cerebras provider, through LiteLLM. Use the `cerebras` skill. Structured output uses a Pydantic model: `message: str`, `trades: list[{ticker, side, quantity}] = []`, `watchlist_changes: list[{ticker, action: "add"|"remove"}] = []`.
- The prompt includes cash, positions with P&L, the watchlist with live prices, total value, the last 20 messages and the new message. The system prompt follows PLAN.md §9.
- Execution order: watchlist changes first, then trades, each through `service.py`. Each action gets its own result; a failure never aborts the others.
- Storage: the user message is stored on arrival. After a successful LLM call, the assistant message is stored with `actions` set to the results object.
- **Mock mode (`LLM_MOCK=true`), with deterministic rules on the lowercased message, checked in this order:**
  1. contains `"buy"` → message `"Mock: buying 1 AAPL."`, trades `[{AAPL, buy, 1}]`
  2. contains `"sell"` → message `"Mock: selling 1 AAPL."`, trades `[{AAPL, sell, 1}]`
  3. contains `"watch"` → message `"Mock: adding PYPL to your watchlist."`, watchlist_changes `[{PYPL, add}]`
  4. otherwise → message `"Mock: I'm FinAlly, your AI trading assistant. How can I help?"`, no actions

  The mock output goes through the same execution path as real output.

---

## 7. Frontend notes

- Vite dev server on 5173 proxies `/api` to `http://localhost:8000`. Production is same-origin.
- A single `EventSource('/api/stream/prices')`. Connection dot: `onopen` → green; `onerror` with `readyState === CONNECTING` → yellow; `CLOSED` → red.
- Price flash: add `flash-up` or `flash-down` on a price change and remove it after 500 ms (CSS transition).
- Sparklines and the main chart hold a per-ticker ring buffer of SSE prices (last ~300 points) from page load.
- Colours: background `#0d1117`, panels `#161b22`, borders `#30363d`, accent `#ecad0a`, primary `#209dd7`, submit buttons `#753991`, up `#3fb950`, down `#f85149`.
- **`data-testid` attributes are part of the contract with the integration-tester.** Required: `watchlist-row-{TICKER}`, `price-{TICKER}`, `cash-balance`, `total-value`, `connection-status` (with `data-status="connected|reconnecting|disconnected"`), `trade-ticker`, `trade-quantity`, `trade-buy`, `trade-sell`, `trade-error`, `watchlist-add-input`, `watchlist-add-button`, `watchlist-remove-{TICKER}`, `position-row-{TICKER}`, `heatmap`, `heatmap-cell-{TICKER}` (with class `pnl-positive` or `pnl-negative`), `pnl-chart`, `chat-input`, `chat-send`, `chat-message` (repeated, with `data-role`), `chat-loading`, `chat-action` (repeated).

---

## 8. Docker and scripts

- Stage 1, `node:24-slim`: `npm ci && npm run build` in `frontend/` produces `frontend/dist`.
- Stage 2, `python:3.12-slim`: install uv; `WORKDIR /app/backend`; `uv sync --frozen --no-dev`; copy `frontend/dist` to `/app/static`; `EXPOSE 8000`; `CMD uv run uvicorn app.main:app --host 0.0.0.0 --port 8000`. Add a `HEALTHCHECK` on `/api/health`.
- Run with `docker run -d --name finally -p 8000:8000 -v "$(pwd)/db:/app/db" --env-file .env finally`.
- Scripts: build if the image is missing or `--build` is passed; remove an existing container first so they are idempotent; print the URL; open the browser (unless `--no-open`). The stop scripts remove the container but never touch `db/`.
- `test/docker-compose.test.yml`: a `finally-app` service built from the repo root with `LLM_MOCK=true` and a tmpfs or fresh `db`, and a `playwright` service (`mcr.microsoft.com/playwright`) that runs the suite against `http://finally-app:8000` after the healthcheck passes. (Not `app`: `.app` is a real TLD that Chromium forces to HTTPS.)

---

## 9. Phases and success criteria

| Phase | Who | Done when |
|---|---|---|
| A. Foundations (parallel) | db, devops, frontend scaffold | `uv run pytest tests/db` passes; `init_db()` creates and seeds; the Vite app builds and shows a dark shell; Dockerfile and scripts exist |
| B. Backend core | backend-api | All §4 routes except chat work against the real DB and the simulator; `uv run pytest` is green; snapshot task runs |
| C. LLM | llm | `/api/chat` works in mock and real mode; tests cover parsing, malformed output and failed actions |
| D. Frontend complete | frontend | Every PLAN.md §10 element is wired to the live API and SSE; every testid is present; `npm test` and `npm run build` are green |
| E. Container | devops | `scripts/start_mac.sh` gives a working app at :8000; data survives a restart |
| F. E2E | integration-tester | Every PLAN.md §12 scenario passes in `test/docker-compose.test.yml`; `planning/ISSUES.md` has no open items |

The integration-tester writes the tests from this contract during phases A to D and runs them once E is done.
