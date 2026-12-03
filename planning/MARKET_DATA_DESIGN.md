# Market Data Backend — Detailed Design

The implementation design for FinAlly's market data layer: the unified interface, the price cache, the GBM simulator, the Massive (Polygon.io) REST client, and how all of it plugs into FastAPI and the SSE stream.

This document consolidates and supersedes the code in `MARKET_INTERFACE.md`, `MARKET_SIMULATOR.md` and `MASSIVE_API.md`. Those files stay as background (API research, model rationale). Where they disagree with this document, **this document wins**. §15 lists every change and why.

Every code block is meant to be copied into the file named in its header comment. Together they form a complete, working `backend/app/market/` package plus its tests.

---

## Contents

1. Scope and decisions
2. Architecture and lifecycle
3. Package layout and dependencies
4. Models and ticker validation (`models.py`)
5. Price cache (`cache.py`)
6. Unified interface (`source.py`)
7. Simulator (`seeds.py`, `simulator.py`)
8. Massive client (`massive.py`)
9. Factory and startup fallback (`factory.py`)
10. Tracked-ticker set (`tracking.py`)
11. FastAPI integration (lifespan, SSE, watchlist, trades, health)
12. Frontend contract
13. Error handling matrix
14. Tests
15. Changes from the earlier planning docs
16. Implementation checklist

---

## 1. Scope and decisions

### In scope

- One abstract `MarketDataSource` interface, two implementations, chosen by `MASSIVE_API_KEY`.
- An in-memory `PriceCache`, the only thing downstream code reads.
- `GET /api/stream/prices` (SSE).
- The hooks the watchlist, trade, portfolio and LLM code use to get prices and start or stop tracking tickers.

### Out of scope

Historical bars for charts. Charts build up on the frontend from the SSE stream, per PLAN.md. Portfolio snapshots, trades and the LLM are separate modules; this doc only defines how they read prices.

### Decisions (answers to PLAN.md §13 review items)

| # | Question | Decision |
|---|---|---|
| 6 | Baseline for "daily change %" | `open_price` on every quote. Massive: previous session close (`prevDay.c`). Simulator: the seed price at session start. |
| 7 | Removing a held ticker from the watchlist | Tracked set = watchlist ∪ open positions. A ticker stops streaming only when it is in neither. |
| 8 | Trading an untracked ticker | `400 "No price available for {ticker}"`. The user (or LLM) must add it to the watchlist first. |
| 9 | Unknown tickers | Format check first (`^[A-Z]{1,5}(\.[A-Z]{1,2})?$`). Simulator accepts any well-formed symbol, with a stable synthetic seed. Massive accepts it only if the API knows it. |
| 12 | SSE payload | One batched event per change: a JSON array of every tracked quote. Sent only when the cache changed, at most every 500 ms. Heartbeat comment every 15 s. |
| 30 | Massive rate limits | One multi-ticker snapshot call per poll. The free plan has no snapshot access, so it runs in EOD mode (2–4 calls at start, then hourly). |

---

## 2. Architecture and lifecycle

```
                     MASSIVE_API_KEY set and non-empty?
                        /                        \
                   yes /                          \ no
      MassiveDataSource                      SimulatorDataSource
      ├─ snapshot mode (paid): poll 15 s     (GBM tick every 500 ms)
      └─ EOD mode (free): refresh hourly
                        \                          /
                         v   only writer           v
                      ┌──────────────────────────────┐
                      │ PriceCache (in-memory dict)  │
                      │ ticker -> PriceUpdate        │
                      │ version counter              │
                      └──────────────────────────────┘
                         /        |         |       \
              SSE stream   trade route  portfolio   LLM context
         /api/stream/prices  (fill px)  (valuation)  (prices)
```

Rules:

- **Exactly one source and one background task.** The source is the only writer to the cache. Everything else only reads it.
- **Single event loop, no locks.** All cache writes happen on the asyncio loop. Massive does its blocking HTTP in a worker thread (`asyncio.to_thread`) but writes to the cache only after `await` returns, back on the loop.
- **Routes that read the cache should be `async def`.** A sync `def` route runs in FastAPI's threadpool. That works in CPython (dict reads are atomic under the GIL), but `async def` keeps every access on the loop and avoids the question.

### Lifecycle

```
app startup (lifespan)
  1. load .env, init DB
  2. tickers = tracked_tickers(db)            # watchlist ∪ positions
  3. source = await start_market_source(cache, tickers)
       - builds simulator or Massive from env
       - start(): cache now holds a price for every ticker it could price
       - bad Massive key -> log error, fall back to simulator
  4. yield (serve requests)
       - POST /api/watchlist  -> source.add_ticker(t)
       - DELETE /api/watchlist/t, sell to zero -> release_if_untracked(t)
app shutdown
  5. await source.stop()                      # cancels and awaits the task
```

---

## 3. Package layout and dependencies

```
backend/
├── pyproject.toml
├── market_demo.py          # live terminal demo: uv run market_demo.py
├── app/
│   ├── main.py                 # FastAPI app + lifespan (excerpt in §11)
│   ├── deps.py                 # get_cache / get_market dependencies
│   ├── routes/
│   │   ├── stream.py           # GET /api/stream/prices
│   │   ├── watchlist.py        # excerpt in §11
│   │   └── portfolio.py        # excerpt in §11
│   └── market/
│       ├── __init__.py         # public exports
│       ├── models.py           # PriceUpdate, ticker normalisation/validation
│       ├── cache.py            # PriceCache
│       ├── source.py           # MarketDataSource ABC + exceptions
│       ├── seeds.py            # simulator seed table
│       ├── simulator.py        # SimulatorDataSource
│       ├── massive.py          # MassiveDataSource
│       ├── factory.py          # create_market_source, start_market_source
│       └── tracking.py         # tracked_tickers, release_if_untracked
└── tests/
    └── market/
        ├── fakes.py
        ├── test_models.py
        ├── test_cache.py
        ├── test_simulator.py
        ├── test_massive.py
        ├── test_factory.py
        ├── test_interface.py
        └── test_stream.py
```

```bash
cd backend
uv add fastapi "uvicorn[standard]" massive python-dotenv
uv add --dev pytest pytest-asyncio httpx
uv add --dev rich                  # market_demo.py only
```

```toml
# backend/pyproject.toml (excerpt)
[tool.pytest.ini_options]
asyncio_mode = "auto"          # async tests need no decorator
testpaths = ["tests"]
```

```python
# app/market/__init__.py
from .cache import PriceCache
from .factory import create_market_source, start_market_source
from .models import PriceUpdate, is_valid_ticker, normalize_ticker
from .source import (
    MarketDataAuthError,
    MarketDataError,
    MarketDataSource,
    MarketDataUnavailable,
)
from .tracking import release_if_untracked, tracked_tickers

__all__ = [
    "PriceCache", "PriceUpdate", "MarketDataSource",
    "MarketDataError", "MarketDataAuthError", "MarketDataUnavailable",
    "create_market_source", "start_market_source",
    "normalize_ticker", "is_valid_ticker",
    "tracked_tickers", "release_if_untracked",
]
```

### Configuration

| Variable | Default | Effect |
|---|---|---|
| `MASSIVE_API_KEY` | empty | Non-empty selects Massive; otherwise the simulator. |
| `MASSIVE_POLL_SECONDS` | `15` | Snapshot-mode poll interval. Paid plans have no rate limit, so 2–5 works. Minimum 1. Ignored in EOD mode. |
| `SIMULATOR_SEED` | unset | Integer. Makes the simulator's price path reproducible (useful for E2E screenshots). |

---

## 4. Models and ticker validation

```python
# app/market/models.py
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

Direction = Literal["up", "down", "flat"]

# US equity symbols: 1-5 letters, optional share class ("BRK.B").
TICKER_RE = re.compile(r"^[A-Z]{1,5}(\.[A-Z]{1,2})?$")


def normalize_ticker(raw: str) -> str:
    """'  aapl ' -> 'AAPL'. Every caller normalises before touching the market layer."""
    return raw.strip().upper()


def is_valid_ticker(ticker: str) -> bool:
    return bool(TICKER_RE.match(ticker))


@dataclass(frozen=True, slots=True)
class PriceUpdate:
    """One quote. Immutable: the cache replaces it on every write."""

    ticker: str
    price: float            # latest price, full precision
    previous_price: float   # price before this update (drives the flash colour)
    open_price: float       # baseline for daily change %
    timestamp: float        # Unix seconds

    @property
    def change(self) -> float:
        return self.price - self.open_price

    @property
    def change_percent(self) -> float:
        if self.open_price <= 0:
            return 0.0
        return (self.price - self.open_price) / self.open_price * 100

    @property
    def direction(self) -> Direction:
        # Compare at display precision so the UI never flashes green while
        # showing the same price in cents.
        now, before = round(self.price, 2), round(self.previous_price, 2)
        if now > before:
            return "up"
        if now < before:
            return "down"
        return "flat"

    def to_dict(self) -> dict:
        """The SSE / REST wire format. Rounding happens here and nowhere else."""
        return {
            "ticker": self.ticker,
            "price": round(self.price, 2),
            "previous_price": round(self.previous_price, 2),
            "open_price": round(self.open_price, 2),
            "change": round(self.change, 2),
            "change_percent": round(self.change_percent, 2),
            "direction": self.direction,
            "timestamp": round(self.timestamp, 3),
        }
```

Example:

```python
>>> PriceUpdate("AAPL", 191.4237, 191.3011, 190.0, 1764424800.5).to_dict()
{'ticker': 'AAPL', 'price': 191.42, 'previous_price': 191.3, 'open_price': 190.0,
 'change': 1.42, 'change_percent': 0.75, 'direction': 'up', 'timestamp': 1764424800.5}
```

---

## 5. Price cache

```python
# app/market/cache.py
from __future__ import annotations

import math
import time

from .models import PriceUpdate


class PriceCache:
    """Latest quote per ticker. Written only by the active MarketDataSource.

    `version` increases on every write or removal, so the SSE loop can skip
    ticks where nothing changed without comparing prices.
    """

    def __init__(self) -> None:
        self._prices: dict[str, PriceUpdate] = {}
        self._version = 0

    # -- writes (market source only) -------------------------------------

    def update(
        self,
        ticker: str,
        price: float,
        *,
        open_price: float | None = None,
        timestamp: float | None = None,
    ) -> PriceUpdate:
        if not (math.isfinite(price) and price > 0):
            raise ValueError(f"invalid price for {ticker}: {price!r}")

        prev = self._prices.get(ticker)
        if open_price is None or not open_price > 0:
            # Keep the existing baseline; the first write defines it.
            open_price = prev.open_price if prev else price

        quote = PriceUpdate(
            ticker=ticker,
            price=price,
            previous_price=prev.price if prev else price,
            open_price=open_price,
            timestamp=timestamp if timestamp else time.time(),
        )
        self._prices[ticker] = quote
        self._version += 1
        return quote

    def remove(self, ticker: str) -> None:
        if self._prices.pop(ticker, None) is not None:
            self._version += 1

    def clear(self) -> None:
        if self._prices:
            self._prices.clear()
            self._version += 1

    # -- reads (everyone) ------------------------------------------------

    @property
    def version(self) -> int:
        return self._version

    def get(self, ticker: str) -> PriceUpdate | None:
        return self._prices.get(ticker)

    def get_price(self, ticker: str) -> float | None:
        quote = self._prices.get(ticker)
        return quote.price if quote else None

    def snapshot(self) -> list[PriceUpdate]:
        """All quotes, sorted by ticker so the wire order is stable."""
        return [self._prices[t] for t in sorted(self._prices)]

    def tickers(self) -> set[str]:
        return set(self._prices)

    def __contains__(self, ticker: object) -> bool:
        return ticker in self._prices

    def __len__(self) -> int:
        return len(self._prices)
```

Example:

```python
cache = PriceCache()
cache.update("AAPL", 190.0)                  # first write: open = prev = 190.0
cache.update("AAPL", 190.25)                 # prev 190.0, open still 190.0
q = cache.get("AAPL")
assert (q.previous_price, q.open_price, q.direction) == (190.0, 190.0, "up")
assert cache.version == 2
```

---

## 6. Unified interface

```python
# app/market/source.py
from __future__ import annotations

import asyncio
import contextlib
from abc import ABC, abstractmethod

from .cache import PriceCache


class MarketDataError(Exception):
    """Base class for market data failures."""


class MarketDataUnavailable(MarketDataError):
    """Transient: network error, rate limit, provider outage. Routes map it to 503."""


class MarketDataAuthError(MarketDataError):
    """The provider rejected the API key. Startup falls back to the simulator."""


class MarketDataSource(ABC):
    """Contract between a price source and the rest of the backend.

    Rules every implementation follows:
      * Tickers passed in are already normalised (uppercase, stripped).
      * After start() returns, the cache holds a price for every ticker the
        source could price, so the first SSE event is never empty.
      * After add_ticker() returns True, the cache holds a price for it.
      * add_ticker() returns False for a ticker the source does not know, and
        raises MarketDataUnavailable when it cannot tell (network down).
      * After remove_ticker(), the ticker is never written to the cache again.
      * Errors inside the background loop are logged and swallowed. The loop
        never dies and the cache keeps its last good prices.
    """

    #: Shown in logs and /api/health: "simulator", "massive", "massive-eod".
    name: str = "abstract"

    def __init__(self, cache: PriceCache) -> None:
        self.cache = cache
        self._task: asyncio.Task | None = None

    @property
    @abstractmethod
    def tickers(self) -> set[str]:
        """The tickers this source is currently tracking."""

    @abstractmethod
    async def start(self, tickers: list[str]) -> None:
        """Seed the cache for these tickers and start the background task.
        Returns as soon as the initial prices are in the cache."""

    @abstractmethod
    async def add_ticker(self, ticker: str) -> bool:
        """Start tracking a ticker and write its first price. Idempotent."""

    @abstractmethod
    def remove_ticker(self, ticker: str) -> None:
        """Stop tracking a ticker and drop it from the cache. Idempotent."""

    async def stop(self) -> None:
        """Cancel the background task and wait for it to finish."""
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
```

`add_ticker` is `async` because Massive may need a network call to validate the symbol. `remove_ticker` is sync because it never does I/O, so a route can call it from anywhere.

---

## 7. Simulator

### 7.1 Model (summary; rationale in `MARKET_SIMULATOR.md`)

- **GBM, exact log-normal step**, so prices stay positive:
  `S' = S · exp((μ − σ²/2)·dt + σ·√dt·Z)`, with `μ = 0.05` and σ per ticker (0.18–0.55).
- **One tick = one trading minute**: `dt = 1 / (252 · 390) ≈ 1.02e-5`. A σ = 0.30 stock moves about 0.096% (roughly 18¢ on $190) per 500 ms tick. That is visible but believable.
- **Correlation from shared factors**, with no covariance matrix:
  `Z_i = √w_m·M + √w_s·F_sector(i) + √(1−w_m−w_s)·ε_i`, with `w_m = 0.35` and `w_s = 0.30`.
  The result: same sector ρ ≈ 0.65, cross-sector ρ ≈ 0.35, and user-added tickers (no sector) ρ ≈ 0.35 with everything.
- **Events**: on each tick, each ticker has a 0.08% chance of a jump of ±2–5%. That is about one jump a minute across 10 tickers.
- **`open_price`** = the seed price, so "daily change" means "since the session started".

### 7.2 Seeds

```python
# app/market/seeds.py
from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Seed:
    price: float
    sigma: float            # annualised volatility
    sector: str | None      # None = market factor only


# Approximate price levels: realism matters, accuracy does not.
SEEDS: dict[str, Seed] = {
    "AAPL":  Seed(190.0, 0.25, "tech"),
    "GOOGL": Seed(175.0, 0.28, "tech"),
    "MSFT":  Seed(420.0, 0.24, "tech"),
    "AMZN":  Seed(185.0, 0.30, "tech"),
    "META":  Seed(550.0, 0.35, "tech"),
    "NVDA":  Seed(140.0, 0.50, "tech"),
    "NFLX":  Seed(110.0, 0.35, "tech"),
    "TSLA":  Seed(250.0, 0.55, "auto"),
    "JPM":   Seed(200.0, 0.20, "finance"),
    "V":     Seed(280.0, 0.18, "finance"),
}


def seed_for(ticker: str) -> Seed:
    """Table entry for known tickers; otherwise a stable seed derived from the
    symbol, so 'PYPL' always starts at the same price in every session."""
    if ticker in SEEDS:
        return SEEDS[ticker]
    rng = random.Random(f"finally-seed:{ticker}")   # str seeds are deterministic
    return Seed(
        price=round(rng.uniform(20.0, 400.0), 2),
        sigma=round(rng.uniform(0.25, 0.45), 2),
        sector=None,
    )
```

### 7.3 Implementation

```python
# app/market/simulator.py
from __future__ import annotations

import asyncio
import logging
import math
import random
import time

from .cache import PriceCache
from .models import is_valid_ticker
from .seeds import Seed, seed_for
from .source import MarketDataSource

log = logging.getLogger(__name__)

TICK_SECONDS = 0.5
DT = 1 / (252 * 390)            # one trading minute per tick
SQRT_DT = math.sqrt(DT)
MU = 0.05                       # annual drift
W_MARKET = 0.35                 # variance share of the market factor
W_SECTOR = 0.30                 # variance share of the sector factor
EVENT_PROB = 0.0008             # per ticker, per tick
EVENT_MIN, EVENT_MAX = 0.02, 0.05

assert W_MARKET + W_SECTOR < 1


class SimulatorDataSource(MarketDataSource):
    name = "simulator"

    def __init__(
        self,
        cache: PriceCache,
        *,
        rng: random.Random | None = None,
        tick_seconds: float = TICK_SECONDS,
        event_prob: float = EVENT_PROB,
    ) -> None:
        super().__init__(cache)
        self.rng = rng or random.Random()
        self.tick_seconds = tick_seconds
        self.event_prob = event_prob
        self._prices: dict[str, float] = {}   # full precision, insertion-ordered
        self._seeds: dict[str, Seed] = {}

    # -- interface --------------------------------------------------------

    @property
    def tickers(self) -> set[str]:
        return set(self._prices)

    async def start(self, tickers: list[str]) -> None:
        for ticker in tickers:
            if not await self.add_ticker(ticker):
                log.warning("simulator: skipping invalid ticker %r", ticker)
        self._task = asyncio.create_task(self._run(), name="market-simulator")

    async def add_ticker(self, ticker: str) -> bool:
        if not is_valid_ticker(ticker):
            return False
        if ticker not in self._prices:
            seed = seed_for(ticker)
            self._seeds[ticker] = seed
            self._prices[ticker] = seed.price
            self.cache.update(ticker, seed.price, open_price=seed.price)
        return True

    def remove_ticker(self, ticker: str) -> None:
        self._prices.pop(ticker, None)
        self._seeds.pop(ticker, None)
        self.cache.remove(ticker)

    # -- engine -----------------------------------------------------------

    async def _run(self) -> None:
        while True:
            await asyncio.sleep(self.tick_seconds)
            try:
                self.step()
            except Exception:                       # never let the loop die
                log.exception("simulator step failed")

    def step(self, now: float | None = None) -> None:
        """Advance every ticker one tick. Synchronous with no awaits, so tests
        call it directly and nothing can add or remove tickers mid-step."""
        now = time.time() if now is None else now
        gauss = self.rng.gauss
        market = gauss(0.0, 1.0)
        sector_shocks: dict[str, float] = {}

        for ticker, price in self._prices.items():
            seed = self._seeds[ticker]

            if seed.sector is None:
                w_s, sector_shock = 0.0, 0.0
            else:
                w_s = W_SECTOR
                if seed.sector not in sector_shocks:   # draw once per sector per tick
                    sector_shocks[seed.sector] = gauss(0.0, 1.0)
                sector_shock = sector_shocks[seed.sector]

            z = (math.sqrt(W_MARKET) * market
                 + math.sqrt(w_s) * sector_shock
                 + math.sqrt(1.0 - W_MARKET - w_s) * gauss(0.0, 1.0))

            sigma = seed.sigma
            price *= math.exp((MU - 0.5 * sigma * sigma) * DT + sigma * SQRT_DT * z)

            if self.rng.random() < self.event_prob:
                move = self.rng.uniform(EVENT_MIN, EVENT_MAX)
                price *= (1.0 + move) if self.rng.random() < 0.5 else (1.0 - move)

            self._prices[ticker] = price
            self.cache.update(ticker, price, timestamp=now)
```

Usage outside FastAPI (a quick visual check). For the full live demo, with a coloured table, sparklines and scripted watchlist changes, run `uv run market_demo.py` from `backend/` (`--help` lists the options):

```python
import asyncio
from app.market import PriceCache
from app.market.simulator import SimulatorDataSource

async def main():
    cache = PriceCache()
    sim = SimulatorDataSource(cache)
    await sim.start(["AAPL", "MSFT", "JPM", "PYPL"])
    for _ in range(6):
        await asyncio.sleep(0.5)
        print(" ".join(f"{q.ticker}:{q.price:8.2f}{'▲' if q.direction=='up' else '▼' if q.direction=='down' else ' '}"
                       for q in cache.snapshot()))
    await sim.stop()

asyncio.run(main())
```

### 7.4 Tuning

| Constant | Effect |
|---|---|
| `DT` | Overall speed. Doubling it gives about 1.4× larger moves. |
| `W_MARKET`, `W_SECTOR` | How much tickers move together. The sum must stay below 1. |
| `EVENT_PROB`, `EVENT_MIN`, `EVENT_MAX` | How often prices jump, and how far. |

There is no mean reversion and there are no market hours. Over an 8-hour session (about 0.9 simulated years), a σ = 0.55 stock wanders roughly ±50%. That is fine for a demo.

---

## 8. Massive client

### 8.1 Modes

The mode is detected once, at `start()`, by trying a snapshot call:

| Result of first `get_snapshot_all` | Mode | `name` | Refresh | Calls |
|---|---|---|---|---|
| Success | snapshot | `massive` | every `MASSIVE_POLL_SECONDS` (15 s) | 1 per poll, covering all tickers |
| 403 `NOT_AUTHORIZED` (Basic/free plan) | EOD | `massive-eod` | every hour | 2–4 per refresh (grouped daily, two trading days) |
| 401 / unknown key | — | — | raises `MarketDataAuthError` → simulator fallback | — |
| Network error / 5xx after retries | snapshot (assumed) | `massive` | retry on the normal interval | — |

Free-tier budget check (5 requests/minute): start-up uses 1 failed snapshot plus at most 4 grouped calls (e.g. Saturday after Thanksgiving: Fri ✓, Thu holiday ✗, Wed ✓ = 3). After that it uses 2–4 calls an hour. Adding a ticker costs 0 calls, because the whole-market close table is already in memory.

**Price** published from a snapshot is the first non-zero of `last_trade.price`, `min.close`, `day.close`, `prev_day.close`. Between about 3:30 and 4:00 AM ET, `day`/`min` are zeroed and the chain falls through to `prev_day.close`. **Baseline** (`open_price`) is `prev_day.close`.

### 8.2 Implementation

```python
# app/market/massive.py
from __future__ import annotations

import asyncio
import logging
import time
from datetime import date, timedelta
from typing import Any, Callable, Literal

from massive import RESTClient
from massive.exceptions import BadResponse

from .cache import PriceCache
from .source import MarketDataAuthError, MarketDataSource, MarketDataUnavailable

log = logging.getLogger(__name__)

EOD_REFRESH_SECONDS = 3600
EOD_MAX_LOOKBACK_DAYS = 10      # covers any weekend + holiday run


def classify_bad_response(err: BadResponse) -> Literal["not_entitled", "bad_key", "not_found", "other"]:
    """BadResponse carries the response body as its message: massive 2.12
    raises `BadResponse(resp.data.decode("utf-8"))` for any non-200 that
    survives its retries. The exact 401 wording is worth one check with a
    deliberately wrong key."""
    text = str(err)
    if "NOT_AUTHORIZED" in text:
        return "not_entitled"                  # 403: endpoint not in plan
    if "Unknown API Key" in text or "API Key was not provided" in text:
        return "bad_key"                       # 401
    if "NOT_FOUND" in text:
        return "not_found"
    return "other"


def _close(agg: Any) -> float | None:
    value = getattr(agg, "close", None) if agg is not None else None
    return value if value else None            # treats 0 and None alike


class MassiveDataSource(MarketDataSource):
    def __init__(
        self,
        cache: PriceCache,
        api_key: str,
        *,
        poll_seconds: float = 15.0,
        client: Any | None = None,             # injectable for tests
        today: Callable[[], date] = date.today,
    ) -> None:
        super().__init__(cache)
        # Pass the key explicitly: the client's own default is read at import
        # time, before .env may have been loaded.
        self.client = client or RESTClient(api_key=api_key)
        self.poll_seconds = max(float(poll_seconds), 1.0)
        self.mode: Literal["snapshot", "eod"] = "snapshot"
        self._tickers: set[str] = set()
        self._eod: dict[str, tuple[float, float]] = {}   # whole market: ticker -> (close, prev_close)
        self._today = today

    # -- interface --------------------------------------------------------

    @property
    def name(self) -> str:                     # type: ignore[override]
        return "massive-eod" if self.mode == "eod" else "massive"

    @property
    def tickers(self) -> set[str]:
        return set(self._tickers)

    async def start(self, tickers: list[str]) -> None:
        self._tickers = set(tickers)
        try:
            await self._poll_snapshot()
        except BadResponse as err:
            kind = classify_bad_response(err)
            if kind == "bad_key":
                raise MarketDataAuthError("Massive rejected MASSIVE_API_KEY") from err
            if kind == "not_entitled":
                log.info("Massive plan has no snapshot access; using end-of-day prices")
                self.mode = "eod"
                await self._safe(self._poll_eod)
            else:
                log.warning("Massive initial snapshot failed (%s); will retry", err)
        except Exception:
            log.exception("Massive initial snapshot failed; will retry on next poll")

        self._task = asyncio.create_task(self._run(), name="massive-poller")

    async def add_ticker(self, ticker: str) -> bool:
        if ticker in self._tickers and ticker in self.cache:
            return True                         # already tracked: no API call

        if self.mode == "eod":
            if not self._eod:                   # start-up EOD load failed earlier
                try:
                    self._eod = await asyncio.to_thread(self._fetch_eod)
                except Exception as err:
                    raise MarketDataUnavailable(str(err)) from err
            if ticker not in self._eod:
                return False
            self._tickers.add(ticker)
            self._write_eod(ticker)
            return True

        try:
            snap = await asyncio.to_thread(self.client.get_snapshot_ticker, "stocks", ticker)
        except BadResponse as err:
            if classify_bad_response(err) in ("not_found", "other"):
                return False                    # 404 / 400: unknown symbol
            raise MarketDataUnavailable(str(err)) from err
        except Exception as err:                # network, retries exhausted
            raise MarketDataUnavailable(str(err)) from err

        if not snap:
            return False
        self._tickers.add(ticker)               # add first: _write_snapshot filters on it
        if not self._write_snapshot(snap):
            self._tickers.discard(ticker)
            return False
        return True

    def remove_ticker(self, ticker: str) -> None:
        self._tickers.discard(ticker)
        self.cache.remove(ticker)

    # -- polling ----------------------------------------------------------

    async def _run(self) -> None:
        while True:
            interval = EOD_REFRESH_SECONDS if self.mode == "eod" else self.poll_seconds
            await asyncio.sleep(interval)
            await self.poll_once()

    async def poll_once(self) -> None:
        """One refresh. Never raises; on failure the cache keeps its last prices."""
        await self._safe(self._poll_eod if self.mode == "eod" else self._poll_snapshot)

    async def _safe(self, fn: Callable[[], Any]) -> None:
        try:
            await fn()
        except Exception:
            log.exception("Massive %s poll failed; keeping last prices", self.mode)

    async def _poll_snapshot(self) -> None:
        if not self._tickers:
            return
        snaps = await asyncio.to_thread(
            self.client.get_snapshot_all, "stocks", tickers=sorted(self._tickers)
        )
        for snap in snaps or []:
            self._write_snapshot(snap)

    def _write_snapshot(self, snap: Any) -> bool:
        ticker = getattr(snap, "ticker", None)
        # A poll that started before remove_ticker() must not resurrect the ticker.
        if ticker not in self._tickers:
            return False

        last_trade = getattr(snap, "last_trade", None)
        prev_close = _close(getattr(snap, "prev_day", None))
        price = (
            (getattr(last_trade, "price", None) or None)
            or _close(getattr(snap, "min", None))
            or _close(getattr(snap, "day", None))
            or prev_close
        )
        if not price:
            return False

        updated = getattr(snap, "updated", None)
        ts = updated / 1e9 if updated else time.time()     # nanoseconds -> seconds
        self.cache.update(ticker, float(price), open_price=prev_close, timestamp=ts)
        return True

    # -- end-of-day mode --------------------------------------------------

    async def _poll_eod(self) -> None:
        self._eod = await asyncio.to_thread(self._fetch_eod)
        for ticker in sorted(self._tickers):
            self._write_eod(ticker)

    def _write_eod(self, ticker: str) -> None:
        if ticker in self._eod and ticker in self._tickers:
            close, prev_close = self._eod[ticker]
            self.cache.update(ticker, close, open_price=prev_close)

    def _fetch_eod(self) -> dict[str, tuple[float, float]]:
        """Closes for the whole market from the two most recent trading days.
        Runs in a worker thread. Starts from yesterday because today's bar may
        not be published (or entitled) yet."""
        days: list[dict[str, float]] = []
        d = self._today() - timedelta(days=1)
        for _ in range(EOD_MAX_LOOKBACK_DAYS):
            bars = self.client.get_grouped_daily_aggs(d.isoformat(), adjusted=True)
            if bars:
                days.append({b.ticker: b.close for b in bars if b.close})
                if len(days) == 2:
                    break
            d -= timedelta(days=1)
        if len(days) < 2:
            raise MarketDataUnavailable("could not find two recent trading days")
        latest, prior = days
        return {t: (c, prior.get(t, c)) for t, c in latest.items()}
```

Notes:

- In EOD mode the cache is rewritten hourly with the same closes, so `previous_price == price` and `direction == "flat"`. The UI does not flash. That is correct for end-of-day data.
- The client retries 413/429/499/5xx itself (3 retries, small backoff). Whatever still fails reaches `poll_once` and is logged.
- `_eod` holds about 10k `(float, float)` pairs (under 1 MB). That is what makes `add_ticker` free in EOD mode.
- Starter/Developer plans are 15-minute delayed. Only Advanced/Business are real-time. The UI does not need to know which.

### 8.3 Raw REST equivalent (for debugging with curl)

```bash
curl -s -H "Authorization: Bearer $MASSIVE_API_KEY" "https://api.massive.com/v2/snapshot/locale/us/markets/stocks/tickers?tickers=AAPL,MSFT" | python -m json.tool
```

```bash
curl -s -H "Authorization: Bearer $MASSIVE_API_KEY" "https://api.massive.com/v2/aggs/grouped/locale/us/market/stocks/2026-11-27?adjusted=true" | python -c "import json,sys; r=json.load(sys.stdin); print(r['resultsCount'], [x for x in r['results'] if x['T']=='AAPL'])"
```

---

## 9. Factory and startup fallback

```python
# app/market/factory.py
from __future__ import annotations

import logging
import os
import random
from collections.abc import Mapping

from .cache import PriceCache
from .source import MarketDataAuthError, MarketDataSource

log = logging.getLogger(__name__)


def _float_env(env: Mapping[str, str], name: str, default: float) -> float:
    raw = (env.get(name) or "").strip()
    try:
        return float(raw) if raw else default
    except ValueError:
        log.warning("%s=%r is not a number; using %s", name, raw, default)
        return default


def create_market_source(cache: PriceCache, env: Mapping[str, str] | None = None) -> MarketDataSource:
    """MASSIVE_API_KEY set and non-empty -> Massive, otherwise the simulator."""
    env = os.environ if env is None else env
    api_key = (env.get("MASSIVE_API_KEY") or "").strip()

    if api_key:
        from .massive import MassiveDataSource     # lazy: keeps simulator start fast
        return MassiveDataSource(
            cache, api_key, poll_seconds=_float_env(env, "MASSIVE_POLL_SECONDS", 15.0)
        )

    from .simulator import SimulatorDataSource
    seed = (env.get("SIMULATOR_SEED") or "").strip()
    rng = random.Random(int(seed)) if seed.lstrip("-").isdigit() else None
    return SimulatorDataSource(cache, rng=rng)


async def start_market_source(
    cache: PriceCache, tickers: list[str], env: Mapping[str, str] | None = None
) -> MarketDataSource:
    """Create and start the configured source. A rejected Massive key must not
    take the whole app down, so it logs loudly and falls back to the simulator."""
    source = create_market_source(cache, env)
    try:
        await source.start(tickers)
    except MarketDataAuthError:
        log.error("MASSIVE_API_KEY was rejected; falling back to the simulator")
        await source.stop()
        cache.clear()
        from .simulator import SimulatorDataSource
        source = SimulatorDataSource(cache)
        await source.start(tickers)
    return source
```

---

## 10. Tracked-ticker set

The source tracks the **watchlist ∪ open positions** for the user. These helpers keep that invariant. They take a `sqlite3.Connection`. Adapt them to whatever DB helper the backend agent builds; the SQL is what matters.

```python
# app/market/tracking.py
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
```

---

## 11. FastAPI integration

### 11.1 Lifespan and dependencies

```python
# app/main.py (excerpt)
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI

# Load .env before anything reads os.environ. Repo root = backend/..
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from app import db                                    # noqa: E402  (backend agent's module)
from app.market import PriceCache, start_market_source, tracked_tickers  # noqa: E402
from app.routes import portfolio, stream, watchlist   # noqa: E402

log = logging.getLogger("finally")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()                                      # create + seed if needed
    with db.connect() as conn:
        tickers = tracked_tickers(conn)

    cache = PriceCache()
    market = await start_market_source(cache, tickers)
    app.state.prices = cache
    app.state.market = market
    log.info("market data: %s, %d tickers", market.name, len(cache))
    try:
        yield
    finally:
        await market.stop()


app = FastAPI(title="FinAlly", lifespan=lifespan)
app.include_router(stream.router)
app.include_router(watchlist.router)
app.include_router(portfolio.router)
# static files mounted last (see PLAN.md §11)
```

```python
# app/deps.py
from fastapi import Request

from app.market import MarketDataSource, PriceCache


def get_cache(request: Request) -> PriceCache:
    return request.app.state.prices


def get_market(request: Request) -> MarketDataSource:
    return request.app.state.market
```

### 11.2 SSE stream

```python
# app/routes/stream.py
from __future__ import annotations

import asyncio
import json
import time

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.deps import get_cache
from app.market import PriceCache

router = APIRouter()

PUSH_INTERVAL = 0.5          # seconds between cache checks
HEARTBEAT_SECONDS = 15.0     # keeps proxies from closing idle streams (EOD mode)
RETRY_MS = 2000              # EventSource reconnect delay


def encode_prices_event(cache: PriceCache) -> str:
    """One SSE message: a JSON array of every tracked quote."""
    payload = json.dumps([q.to_dict() for q in cache.snapshot()], separators=(",", ":"))
    return f"data: {payload}\n\n"


async def price_events(request: Request, cache: PriceCache):
    yield f"retry: {RETRY_MS}\n\n"
    last_version = -1                      # forces an immediate first event
    last_sent = time.monotonic()
    while not await request.is_disconnected():
        if cache.version != last_version:
            last_version = cache.version
            last_sent = time.monotonic()
            yield encode_prices_event(cache)
        elif time.monotonic() - last_sent >= HEARTBEAT_SECONDS:
            last_sent = time.monotonic()
            yield ": ping\n\n"             # SSE comment, ignored by EventSource
        await asyncio.sleep(PUSH_INTERVAL)


@router.get("/api/stream/prices")
async def stream_prices(request: Request, cache: PriceCache = Depends(get_cache)):
    return StreamingResponse(
        price_events(request, cache),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",     # disable proxy buffering if one sits in front
        },
    )
```

What a client sees:

```
retry: 2000

data: [{"ticker":"AAPL","price":191.42,"previous_price":191.3,"open_price":190.0,"change":1.42,"change_percent":0.75,"direction":"up","timestamp":1764424800.5},{"ticker":"AMZN",...}]

data: [...]

: ping
```

```bash
curl -N http://localhost:8000/api/stream/prices
```

### 11.3 Watchlist routes (market-data parts)

```python
# app/routes/watchlist.py (excerpt)
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.db import get_conn                       # backend agent's dependency
from app.deps import get_market
from app.market import (
    MarketDataSource, MarketDataUnavailable, is_valid_ticker, normalize_ticker, release_if_untracked,
)

router = APIRouter(prefix="/api/watchlist")


class AddTicker(BaseModel):
    ticker: str


@router.get("")
async def list_watchlist(market: MarketDataSource = Depends(get_market), conn=Depends(get_conn)):
    rows = conn.execute(
        "SELECT ticker, added_at FROM watchlist WHERE user_id = 'default' ORDER BY added_at"
    ).fetchall()
    out = []
    for ticker, added_at in rows:
        quote = market.cache.get(ticker)
        out.append({"ticker": ticker, "added_at": added_at, "quote": quote.to_dict() if quote else None})
    return out


@router.post("", status_code=201)
async def add_to_watchlist(body: AddTicker, market: MarketDataSource = Depends(get_market),
                           conn=Depends(get_conn)):
    ticker = normalize_ticker(body.ticker)
    if not is_valid_ticker(ticker):
        raise HTTPException(400, f"Invalid ticker symbol: {body.ticker!r}")
    try:
        known = await market.add_ticker(ticker)
    except MarketDataUnavailable:
        raise HTTPException(503, "Market data is temporarily unavailable; try again shortly")
    if not known:
        raise HTTPException(400, f"Unknown ticker: {ticker}")

    conn.execute(
        "INSERT OR IGNORE INTO watchlist (id, user_id, ticker, added_at) "
        "VALUES (lower(hex(randomblob(16))), 'default', ?, datetime('now'))",
        (ticker,),
    )
    conn.commit()
    return {"ticker": ticker, "quote": market.cache.get(ticker).to_dict()}


@router.delete("/{ticker}")
async def remove_from_watchlist(ticker: str, market: MarketDataSource = Depends(get_market),
                                conn=Depends(get_conn)):
    ticker = normalize_ticker(ticker)
    cur = conn.execute("DELETE FROM watchlist WHERE user_id = 'default' AND ticker = ?", (ticker,))
    conn.commit()
    if cur.rowcount == 0:
        raise HTTPException(404, f"{ticker} is not in the watchlist")
    released = release_if_untracked(market, conn, ticker)   # keeps streaming if still held
    return {"ticker": ticker, "removed": True, "still_streaming": not released}
```

### 11.4 Trade route (market-data parts)

```python
# app/routes/portfolio.py (excerpt)
@router.post("/api/portfolio/trade")
async def trade(body: TradeRequest, market: MarketDataSource = Depends(get_market),
                conn=Depends(get_conn)):
    ticker = normalize_ticker(body.ticker)
    price = market.cache.get_price(ticker)
    if price is None:
        raise HTTPException(400, f"No price available for {ticker}; add it to the watchlist first")

    result = execute_trade(conn, ticker, body.side, body.quantity, price)   # portfolio module
    if body.side == "sell" and result.remaining_quantity == 0:
        release_if_untracked(market, conn, ticker)
    return result.to_dict()
```

The fill price is the cache price at request time, at full precision. The portfolio module decides whether to round it to cents before storing it. Recommended: store `round(price, 2)` so it matches what the user saw.

The LLM chat flow and portfolio valuation use the same calls: `cache.get_price(t)` for each position and `cache.snapshot()` for the watchlist context.

### 11.5 Health

```python
@app.get("/api/health")
async def health(request: Request):
    return {
        "status": "ok",
        "market_source": request.app.state.market.name,   # simulator | massive | massive-eod
        "tickers": len(request.app.state.prices),
    }
```

---

## 12. Frontend contract

```ts
// frontend: types/market.ts
export type Direction = "up" | "down" | "flat";

export interface PriceUpdate {
  ticker: string;
  price: number;            // rounded to cents
  previous_price: number;
  open_price: number;       // baseline for daily change
  change: number;           // price - open_price
  change_percent: number;   // vs open_price, already x100 (0.75 means 0.75%)
  direction: Direction;     // vs previous_price, at cent precision
  timestamp: number;        // Unix seconds (float)
}

// Each SSE message's data is PriceUpdate[] — all tracked tickers, sorted by ticker.
```

```ts
// frontend: hooks/usePriceStream.ts (sketch; the frontend agent owns the real one)
import { useEffect, useRef, useState } from "react";
import type { PriceUpdate } from "@/types/market";

export type StreamStatus = "connected" | "reconnecting" | "disconnected";

export function usePriceStream(onPrices: (updates: PriceUpdate[]) => void) {
  const [status, setStatus] = useState<StreamStatus>("reconnecting");
  const handler = useRef(onPrices);
  handler.current = onPrices;

  useEffect(() => {
    const es = new EventSource("/api/stream/prices");
    es.onopen = () => setStatus("connected");
    es.onmessage = (e) => handler.current(JSON.parse(e.data) as PriceUpdate[]);
    es.onerror = () =>
      setStatus(es.readyState === EventSource.CLOSED ? "disconnected" : "reconnecting");
    return () => es.close();
  }, []);

  return status;
}
```

Client rules:

- **Flash:** apply the green/red class when `direction !== "flat"`.
- **Sparklines:** append a point only when a ticker's `timestamp` changed since the last point. With Massive, most messages repeat the timestamp for EOD tickers.
- **Removed tickers** disappear from the array. Treat the array as the full current set.
- **Live totals** (header value, P&L) = positions × latest SSE prices, computed on the client (PLAN.md review item 13).

---

## 13. Error handling matrix

| Situation | Behaviour | User sees |
|---|---|---|
| No `MASSIVE_API_KEY` | Simulator | Prices move every 500 ms |
| Key valid, paid plan | Snapshot mode, poll 15 s | Prices update every poll |
| Key valid, free plan | EOD mode, hourly refresh | Last close; no flashing |
| Key rejected (401) | `MarketDataAuthError` → simulator, ERROR log | Simulated prices; `/api/health` says `simulator` |
| Network down at start-up | Logged; cache empty; retry each interval | Empty watchlist prices until the first successful poll |
| Poll fails (429, 5xx, timeout) | Logged; last prices kept | Stale prices; no error |
| Add unknown ticker | `add_ticker` → False → 400 `Unknown ticker: XYZ` | Inline error |
| Add malformed ticker (`"12$"`) | Route rejects before the source → 400 `Invalid ticker symbol` | Inline error |
| Add ticker while Massive is unreachable | `MarketDataUnavailable` → 503 | "temporarily unavailable" |
| Trade on an untracked ticker | 400 `No price available for XYZ` | Inline error (LLM relays it) |
| Simulator `step()` raises (bug) | Logged; loop continues | Nothing |
| SSE client disconnects | Generator exits on the next check (≤500 ms) | — |

---

## 14. Tests

All under `backend/tests/market/`. None of them touch the network. Run them with:

```bash
cd backend && uv run pytest tests/market -q
```

### 14.1 Fakes

```python
# tests/market/fakes.py
from __future__ import annotations

from types import SimpleNamespace as NS

from massive.exceptions import BadResponse

NOT_AUTHORIZED = '{"status":"NOT_AUTHORIZED","message":"You are not entitled to this data."}'
BAD_KEY = '{"status":"ERROR","error":"Unknown API Key"}'
NOT_FOUND = '{"status":"NOT_FOUND","message":"Ticker not found."}'


def snap(ticker, *, last=None, minute=None, day=None, prev=None, updated=None):
    """Build an object shaped like massive's TickerSnapshot."""
    agg = lambda c: NS(close=c) if c is not None else None   # noqa: E731
    return NS(
        ticker=ticker,
        last_trade=NS(price=last) if last is not None else None,
        min=agg(minute),
        day=agg(day),
        prev_day=agg(prev),
        updated=updated,
    )


class FakeMassiveClient:
    def __init__(self, snapshots=None, grouped=None, snapshot_error=None):
        self.snapshots: dict = dict(snapshots or {})   # ticker -> snap
        self.grouped: dict = dict(grouped or {})       # "YYYY-MM-DD" -> {ticker: close}
        self.snapshot_error: Exception | None = snapshot_error
        self.calls: list[tuple] = []

    def get_snapshot_all(self, market_type, tickers=None, **kw):
        self.calls.append(("snapshot_all", tuple(tickers or ())))
        if self.snapshot_error:
            raise self.snapshot_error
        return [self.snapshots[t] for t in tickers if t in self.snapshots]

    def get_snapshot_ticker(self, market_type, ticker, **kw):
        self.calls.append(("snapshot_ticker", ticker))
        if self.snapshot_error:
            raise self.snapshot_error
        if ticker not in self.snapshots:
            raise BadResponse(NOT_FOUND)
        return self.snapshots[ticker]

    def get_grouped_daily_aggs(self, date, adjusted=None, **kw):
        self.calls.append(("grouped", date))
        return [NS(ticker=t, close=c) for t, c in self.grouped.get(date, {}).items()]
```

### 14.2 Models and cache

```python
# tests/market/test_models.py
import pytest
from app.market.models import PriceUpdate, is_valid_ticker, normalize_ticker


@pytest.mark.parametrize("price,prev,expected", [
    (101.0, 100.0, "up"), (99.0, 100.0, "down"), (100.0, 100.0, "flat"),
    (100.001, 100.0, "flat"),          # same at cent precision
])
def test_direction(price, prev, expected):
    assert PriceUpdate("AAPL", price, prev, 100.0, 0.0).direction == expected


def test_to_dict_rounds_and_has_all_keys():
    d = PriceUpdate("AAPL", 191.4237, 191.3011, 190.0, 1.0).to_dict()
    assert d == {"ticker": "AAPL", "price": 191.42, "previous_price": 191.3, "open_price": 190.0,
                 "change": 1.42, "change_percent": 0.75, "direction": "up", "timestamp": 1.0}


def test_change_percent_zero_open_is_safe():
    assert PriceUpdate("X", 1.0, 1.0, 0.0, 0.0).change_percent == 0.0


@pytest.mark.parametrize("t,ok", [("AAPL", True), ("BRK.B", True), ("V", True),
                                  ("", False), ("123", False), ("TOOLONG", False), ("A$", False)])
def test_ticker_validation(t, ok):
    assert is_valid_ticker(t) is ok


def test_normalize():
    assert normalize_ticker("  aapl ") == "AAPL"
```

```python
# tests/market/test_cache.py
import pytest
from app.market import PriceCache


def test_previous_and_open_tracking():
    c = PriceCache()
    c.update("AAPL", 100.0)
    c.update("AAPL", 101.0)
    c.update("AAPL", 102.0)
    q = c.get("AAPL")
    assert (q.price, q.previous_price, q.open_price) == (102.0, 101.0, 100.0)


def test_explicit_open_price_overrides():
    c = PriceCache()
    c.update("AAPL", 100.0, open_price=95.0)
    assert c.get("AAPL").open_price == 95.0
    c.update("AAPL", 101.0, open_price=None)
    assert c.get("AAPL").open_price == 95.0


def test_version_and_remove():
    c = PriceCache()
    c.update("AAPL", 1.0); c.update("MSFT", 2.0)
    assert c.version == 2
    c.remove("AAPL"); c.remove("AAPL")          # second remove is a no-op
    assert c.version == 3 and "AAPL" not in c and len(c) == 1


def test_snapshot_sorted():
    c = PriceCache()
    for t in ["MSFT", "AAPL", "JPM"]:
        c.update(t, 1.0)
    assert [q.ticker for q in c.snapshot()] == ["AAPL", "JPM", "MSFT"]


@pytest.mark.parametrize("bad", [0.0, -1.0, float("nan"), float("inf")])
def test_rejects_bad_prices(bad):
    with pytest.raises(ValueError):
        PriceCache().update("AAPL", bad)
```

### 14.3 Simulator

```python
# tests/market/test_simulator.py
import asyncio
import math
import random
import statistics

from app.market import PriceCache
from app.market.seeds import SEEDS, seed_for
from app.market.simulator import DT, SimulatorDataSource

TICKERS = ["AAPL", "MSFT", "JPM"]


async def make(event_prob=0.0, seed=42, tickers=TICKERS):
    sim = SimulatorDataSource(PriceCache(), rng=random.Random(seed), event_prob=event_prob)
    for t in tickers:
        assert await sim.add_ticker(t)
    return sim


def log_returns(sim, ticker, n):
    out, prev = [], sim.cache.get_price(ticker)
    for _ in range(n):
        sim.step(now=0.0)
        cur = sim.cache.get_price(ticker)
        out.append(math.log(cur / prev)); prev = cur
    return out


async def test_start_seeds_cache_and_stop_cancels():
    sim = SimulatorDataSource(PriceCache(), tick_seconds=0.05)
    await sim.start(["AAPL", "MSFT"])
    q = sim.cache.get("AAPL")
    assert q.price == q.open_price == SEEDS["AAPL"].price
    v0 = sim.cache.version
    await asyncio.sleep(0.2)
    assert sim.cache.version >= v0 + 4            # >= 2 ticks x 2 tickers
    await sim.stop()
    v1 = sim.cache.version
    await asyncio.sleep(0.15)
    assert sim.cache.version == v1


async def test_prices_positive_and_open_fixed():
    sim = await make(event_prob=0.01)
    for _ in range(10_000):
        sim.step(now=0.0)
    for t in TICKERS:
        q = sim.cache.get(t)
        assert q.price > 0 and q.open_price == SEEDS[t].price


async def test_volatility_matches_sigma():
    sim = await make()
    rets = log_returns(sim, "AAPL", 20_000)
    expected = SEEDS["AAPL"].sigma * math.sqrt(DT)
    assert abs(statistics.stdev(rets) - expected) / expected < 0.05


async def test_correlation_structure():
    sim = await make()
    series = {t: [] for t in TICKERS}
    prev = {t: sim.cache.get_price(t) for t in TICKERS}
    for _ in range(20_000):
        sim.step(now=0.0)
        for t in TICKERS:
            cur = sim.cache.get_price(t); series[t].append(math.log(cur / prev[t])); prev[t] = cur
    assert abs(statistics.correlation(series["AAPL"], series["MSFT"]) - 0.65) < 0.05
    assert abs(statistics.correlation(series["AAPL"], series["JPM"]) - 0.35) < 0.05


async def test_events_fire():
    sim = await make(event_prob=1.0)
    for r in log_returns(sim, "AAPL", 200):
        assert abs(r) > 0.015                      # >= 2% jump minus GBM noise margin


async def test_deterministic():
    a, b = await make(seed=7), await make(seed=7)
    for _ in range(100):
        a.step(now=0.0); b.step(now=0.0)
    assert [q.price for q in a.cache.snapshot()] == [q.price for q in b.cache.snapshot()]


async def test_unknown_and_invalid_tickers():
    sim = await make(tickers=[])
    assert await sim.add_ticker("PYPL")
    assert 20 <= sim.cache.get_price("PYPL") <= 400
    assert seed_for("PYPL") == seed_for("PYPL")
    assert not await sim.add_ticker("123")
    assert not await sim.add_ticker("")


async def test_remove_is_permanent():
    sim = await make()
    sim.remove_ticker("AAPL")
    sim.step(now=0.0)
    assert "AAPL" not in sim.cache and "AAPL" not in sim.tickers
```

### 14.4 Massive

```python
# tests/market/test_massive.py
from datetime import date

import pytest
from massive.exceptions import BadResponse

from app.market import MarketDataAuthError, MarketDataUnavailable, PriceCache
from app.market.massive import MassiveDataSource

from .fakes import BAD_KEY, NOT_AUTHORIZED, FakeMassiveClient, snap

SAT_AFTER_THANKSGIVING = date(2026, 11, 28)


def source(client, **kw):
    return MassiveDataSource(PriceCache(), "test-key", client=client, **kw)


async def test_snapshot_mode_price_baseline_timestamp():
    client = FakeMassiveClient(snapshots={
        "AAPL": snap("AAPL", last=193.12, day=193.1, prev=191.58, updated=1_764_424_800_000_000_000)})
    src = source(client)
    await src.start(["AAPL"])
    q = src.cache.get("AAPL")
    assert (q.price, q.open_price, q.timestamp) == (193.12, 191.58, 1_764_424_800.0)
    assert src.name == "massive"
    await src.stop()


@pytest.mark.parametrize("kw,expected", [
    (dict(last=193.12, minute=193.0, day=192.0, prev=191.0), 193.12),
    (dict(minute=193.0, day=192.0, prev=191.0), 193.0),
    (dict(minute=0.0, day=192.0, prev=191.0), 192.0),
    (dict(minute=0.0, day=0.0, prev=191.0), 191.0),       # early morning reset
])
async def test_price_fallback_chain(kw, expected):
    src = source(FakeMassiveClient(snapshots={"AAPL": snap("AAPL", **kw)}))
    await src.start(["AAPL"])
    assert src.cache.get_price("AAPL") == expected
    await src.stop()


async def test_one_call_per_poll_for_all_tickers():
    client = FakeMassiveClient(snapshots={t: snap(t, last=10.0, prev=9.0) for t in ["AAPL", "MSFT"]})
    src = source(client)
    await src.start(["MSFT", "AAPL"])
    await src.poll_once()
    assert client.calls == [("snapshot_all", ("AAPL", "MSFT"))] * 2
    await src.stop()


async def test_free_plan_switches_to_eod_and_skips_holiday():
    client = FakeMassiveClient(
        snapshot_error=BadResponse(NOT_AUTHORIZED),
        grouped={"2026-11-27": {"AAPL": 191.0, "PYPL": 70.0},     # Fri
                 "2026-11-25": {"AAPL": 189.0}},                  # Wed (Thu = holiday)
    )
    src = source(client, today=lambda: SAT_AFTER_THANKSGIVING)
    await src.start(["AAPL"])
    assert src.name == "massive-eod"
    q = src.cache.get("AAPL")
    assert (q.price, q.open_price) == (191.0, 189.0)
    assert [c[1] for c in client.calls if c[0] == "grouped"] == ["2026-11-27", "2026-11-26", "2026-11-25"]

    n = len(client.calls)
    assert await src.add_ticker("PYPL") is True                    # from the in-memory table
    assert await src.add_ticker("ZZZZ") is False
    assert len(client.calls) == n                                  # no API calls
    await src.stop()


async def test_bad_key_raises_auth_error():
    src = source(FakeMassiveClient(snapshot_error=BadResponse(BAD_KEY)))
    with pytest.raises(MarketDataAuthError):
        await src.start(["AAPL"])


async def test_network_error_at_start_does_not_crash():
    src = source(FakeMassiveClient(snapshot_error=ConnectionError("down")))
    await src.start(["AAPL"])
    assert "AAPL" not in src.cache
    await src.stop()


async def test_poll_failure_keeps_last_prices():
    client = FakeMassiveClient(snapshots={"AAPL": snap("AAPL", last=100.0, prev=99.0)})
    src = source(client)
    await src.start(["AAPL"])
    client.snapshot_error = RuntimeError("boom")
    await src.poll_once()                                          # must not raise
    assert src.cache.get_price("AAPL") == 100.0
    await src.stop()


async def test_add_ticker_unknown_and_unavailable():
    client = FakeMassiveClient(snapshots={"AAPL": snap("AAPL", last=1.0, prev=1.0),
                                          "PYPL": snap("PYPL", last=70.0, prev=69.0)})
    src = source(client)
    await src.start(["AAPL"])
    assert await src.add_ticker("PYPL") is True and src.cache.get_price("PYPL") == 70.0
    assert await src.add_ticker("ZZZZ") is False
    client.snapshot_error = ConnectionError("down")
    with pytest.raises(MarketDataUnavailable):
        await src.add_ticker("NEWT")
    await src.stop()


async def test_removed_ticker_not_resurrected_by_in_flight_poll():
    src = source(FakeMassiveClient(snapshots={"AAPL": snap("AAPL", last=1.0, prev=1.0)}))
    await src.start(["AAPL"])
    src.remove_ticker("AAPL")
    assert src._write_snapshot(snap("AAPL", last=2.0, prev=1.0)) is False
    assert "AAPL" not in src.cache
    await src.stop()
```

### 14.5 Factory, interface conformance, stream

```python
# tests/market/test_factory.py
from app.market import PriceCache, create_market_source, start_market_source
from app.market.massive import MassiveDataSource
from app.market.simulator import SimulatorDataSource


def test_selection():
    c = PriceCache()
    assert isinstance(create_market_source(c, {}), SimulatorDataSource)
    assert isinstance(create_market_source(c, {"MASSIVE_API_KEY": "   "}), SimulatorDataSource)
    src = create_market_source(c, {"MASSIVE_API_KEY": "k", "MASSIVE_POLL_SECONDS": "5"})
    assert isinstance(src, MassiveDataSource) and src.poll_seconds == 5.0


def test_bad_poll_seconds_falls_back_to_default():
    src = create_market_source(PriceCache(), {"MASSIVE_API_KEY": "k", "MASSIVE_POLL_SECONDS": "fast"})
    assert src.poll_seconds == 15.0


async def test_auth_failure_falls_back_to_simulator(monkeypatch):
    from massive.exceptions import BadResponse
    from .fakes import BAD_KEY, FakeMassiveClient

    monkeypatch.setattr("app.market.massive.RESTClient",
                        lambda api_key: FakeMassiveClient(snapshot_error=BadResponse(BAD_KEY)))
    cache = PriceCache()
    src = await start_market_source(cache, ["AAPL"], {"MASSIVE_API_KEY": "bad"})
    assert src.name == "simulator" and "AAPL" in cache
    await src.stop()
```

```python
# tests/market/test_interface.py
import random

import pytest

from app.market import MarketDataSource, PriceCache
from app.market.massive import MassiveDataSource
from app.market.simulator import SimulatorDataSource

from .fakes import FakeMassiveClient, snap

UNIVERSE = ["AAPL", "MSFT", "PYPL"]


@pytest.fixture(params=["simulator", "massive"])
def src(request) -> MarketDataSource:
    cache = PriceCache()
    if request.param == "simulator":
        return SimulatorDataSource(cache, rng=random.Random(1))
    client = FakeMassiveClient(
        snapshots={t: snap(t, last=100.0 + i, prev=99.0) for i, t in enumerate(UNIVERSE)})
    return MassiveDataSource(cache, "k", client=client)


async def test_contract(src):
    await src.start(["AAPL", "MSFT"])
    assert {"AAPL", "MSFT"} <= src.cache.tickers()            # seeded on start
    assert await src.add_ticker("PYPL") and "PYPL" in src.cache
    assert await src.add_ticker("PYPL")                       # idempotent
    assert not await src.add_ticker("123")                    # unknown/invalid
    src.remove_ticker("MSFT"); src.remove_ticker("MSFT")      # idempotent
    assert "MSFT" not in src.cache and "MSFT" not in src.tickers
    await src.stop(); await src.stop()                        # idempotent
```

```python
# tests/market/test_stream.py
import json

from app.market import PriceCache
from app.routes.stream import encode_prices_event


def test_encode_prices_event():
    c = PriceCache()
    c.update("MSFT", 420.0); c.update("AAPL", 190.0); c.update("AAPL", 190.5)
    msg = encode_prices_event(c)
    assert msg.startswith("data: ") and msg.endswith("\n\n")
    data = json.loads(msg[len("data: "):])
    assert [d["ticker"] for d in data] == ["AAPL", "MSFT"]
    assert data[0]["direction"] == "up" and data[0]["previous_price"] == 190.0
```

An API-level smoke test (e.g. `httpx.AsyncClient` with `ASGITransport`, reading the first `data:` line of `/api/stream/prices`) belongs with the backend's route tests, once `main.py` and the DB exist.

---

## 15. Changes from the earlier planning docs

| Area | Earlier docs | This design | Why |
|---|---|---|---|
| Massive poll vs. remove | `_write_snapshot` wrote whatever came back | Writes only tickers still in `_tickers` | A poll in flight during `remove_ticker` brought the ticker back to life |
| Massive start-up | Any non-403 error propagated out of `start()` | Network errors are logged and retried. 401 raises `MarketDataAuthError` and the app falls back to the simulator | A Wi-Fi blip or a typo in the key should not stop the app from booting |
| EOD lookback | `while len(days) < 2` with no bound | At most 10 days, then `MarketDataUnavailable` | An empty API response could loop forever, eating the 5/min budget |
| `add_ticker` failures | Network errors returned `False` → "Unknown ticker" | Raises `MarketDataUnavailable` → 503 | Users were told a real symbol didn't exist |
| `stop()` | Cancelled the task without awaiting it | Cancels and awaits (in the base class) | Clean shutdown; no "Task was destroyed but it is pending" warnings |
| `direction` | Compared full-precision floats | Compares at cent precision | Avoids a green flash with an unchanged displayed price |
| `change_percent` | Divided by `open_price` unguarded | Returns 0 when the baseline is ≤ 0 | Robustness |
| Simulator sector shock | `setdefault(sector, gauss())` | Draws only when the sector is missing | `setdefault` evaluates its argument eagerly, wasting a draw per ticker |
| Simulator seeds | `seed_for()` re-derived every tick | Stored per ticker on `add_ticker` | Simpler, and cheaper for unknown tickers |
| Ticker format | `^[A-Z][A-Z.]{0,9}$` in the simulator only | Shared `^[A-Z]{1,5}(\.[A-Z]{1,2})?$`, checked in the route | One rule for both sources; rejects `A...` |
| Cache | `open_price or ...`, `remove` always bumped version | Explicit `None`/≤0 check; rejects non-finite prices; `snapshot()` sorted; `clear()` | Correctness and a stable wire order |
| SSE | Data only | `retry:` hint, 15 s heartbeat comment, `X-Accel-Buffering: no` | EOD mode can go an hour without data, and proxies drop idle streams |
| SSE payload | No `change` field | Adds `change` (absolute) | The UI shows both $ and % change |
| Health | — | Reports `market_source` | Makes the fallback visible during debugging |
| Config | — | `SIMULATOR_SEED` | Reproducible demos and E2E runs |

---

## 16. Implementation checklist

1. `uv add fastapi "uvicorn[standard]" massive python-dotenv` and `uv add --dev pytest pytest-asyncio httpx`; set `asyncio_mode = "auto"`.
2. `models.py`, `cache.py`, then run `test_models.py` and `test_cache.py`.
3. `source.py`, `seeds.py`, `simulator.py`, then run `test_simulator.py`.
4. `massive.py`, `tests/market/fakes.py`, then run `test_massive.py`. Check `classify_bad_response` against a real 401/403 body once, if a key is available.
5. `factory.py`, `tracking.py`, `__init__.py`, then run `test_factory.py` and `test_interface.py`.
6. `routes/stream.py`, `deps.py`, lifespan in `main.py`, then run `test_stream.py`.
7. Wire `add_ticker` / `release_if_untracked` into the watchlist and trade routes (§11.3–11.4).
8. Manual check: `uv run uvicorn app.main:app --reload`, then `curl -N localhost:8000/api/stream/prices`. You should see an event every ~500 ms with 10 tickers; `GET /api/health` should show `"market_source": "simulator"`.
9. With a key: set `MASSIVE_API_KEY` and confirm `/api/health` shows `massive` or `massive-eod`, and that prices match the provider.
