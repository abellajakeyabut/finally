# Market Data Interface

The contract between market data sources and the rest of the backend. Two implementations sit behind one interface:

- `MassiveDataSource`, used when `MASSIVE_API_KEY` is set and non-empty. See `MASSIVE_API.md`.
- `SimulatorDataSource`, used otherwise. See `MARKET_SIMULATOR.md`.

Downstream code (SSE, trades, portfolio valuation, the LLM context) reads only from `PriceCache`. It never knows which source is running.

## 1. Data flow

```
                 MASSIVE_API_KEY set?
                  /              \
             yes /                \ no
   MassiveDataSource          SimulatorDataSource
   (polls REST, 15s)          (GBM tick, 500ms)
                  \              /
                   v            v
                    PriceCache  (in-memory, latest price per ticker)
                   /     |      \
     SSE /api/stream   trades   portfolio / LLM context
```

There is one source and one background task, and the source is the only writer to the cache.

## 2. Code layout

```
backend/app/market/
├── __init__.py        # exports create_market_source, PriceCache, PriceUpdate
├── models.py          # PriceUpdate dataclass
├── cache.py           # PriceCache
├── source.py          # MarketDataSource abstract base class
├── simulator.py       # SimulatorDataSource (MARKET_SIMULATOR.md)
├── seeds.py           # seed prices, volatilities, sectors for the simulator
├── massive.py         # MassiveDataSource
└── factory.py         # create_market_source(): env var switch
```

## 3. Models

```python
# models.py
from dataclasses import dataclass, asdict

@dataclass(frozen=True, slots=True)
class PriceUpdate:
    ticker: str
    price: float
    previous_price: float   # price before this update
    open_price: float       # baseline for daily change: prev close (Massive) or session start (simulator)
    timestamp: float        # Unix seconds

    @property
    def change_percent(self) -> float:
        return (self.price - self.open_price) / self.open_price * 100

    @property
    def direction(self) -> str:
        if self.price > self.previous_price:
            return "up"
        if self.price < self.previous_price:
            return "down"
        return "flat"

    def to_dict(self) -> dict:
        return {
            **asdict(self),
            "price": round(self.price, 2),
            "previous_price": round(self.previous_price, 2),
            "open_price": round(self.open_price, 2),
            "change_percent": round(self.change_percent, 2),
            "direction": self.direction,
        }
```

`open_price` answers PLAN.md review item 6 ("Daily change % has no reference price").

## 4. Price cache

```python
# cache.py
import time
from .models import PriceUpdate

class PriceCache:
    def __init__(self) -> None:
        self._prices: dict[str, PriceUpdate] = {}
        self.version = 0   # increments on every write; lets SSE skip unchanged ticks

    def update(self, ticker: str, price: float, open_price: float | None = None,
               timestamp: float | None = None) -> PriceUpdate:
        prev = self._prices.get(ticker)
        update = PriceUpdate(
            ticker=ticker,
            price=price,
            previous_price=prev.price if prev else price,
            open_price=open_price or (prev.open_price if prev else price),
            timestamp=timestamp or time.time(),
        )
        self._prices[ticker] = update
        self.version += 1
        return update

    def get(self, ticker: str) -> PriceUpdate | None:
        return self._prices.get(ticker)

    def get_price(self, ticker: str) -> float | None:
        update = self._prices.get(ticker)
        return update.price if update else None

    def all(self) -> dict[str, PriceUpdate]:
        return dict(self._prices)

    def remove(self, ticker: str) -> None:
        self._prices.pop(ticker, None)
        self.version += 1
```

There is no lock. The whole backend runs on one asyncio event loop, and every write happens on that loop. `MassiveDataSource` makes its blocking HTTP call in a thread but writes to the cache only after `await` returns, back on the loop.

## 5. Abstract interface

```python
# source.py
from abc import ABC, abstractmethod
from .cache import PriceCache

class MarketDataSource(ABC):
    def __init__(self, cache: PriceCache) -> None:
        self.cache = cache

    @abstractmethod
    async def start(self, tickers: list[str]) -> None:
        """Seed the cache for these tickers and start the background task. Returns immediately."""

    @abstractmethod
    async def stop(self) -> None:
        """Cancel the background task."""

    @abstractmethod
    async def add_ticker(self, ticker: str) -> bool:
        """Start tracking a ticker and put its first price in the cache.
        Return False if the ticker is unknown; the route then returns 400."""

    @abstractmethod
    def remove_ticker(self, ticker: str) -> None:
        """Stop tracking a ticker and drop it from the cache."""
```

Rules every implementation follows:

- After `start()` returns, the cache already holds a price for every ticker passed in, so the first SSE event is never empty.
- After `add_ticker()` returns `True`, the cache holds a price for that ticker.
- Errors inside the background loop are logged and swallowed. The loop never dies, and the cache keeps its last good prices.
- Tickers are uppercase. Callers normalise with `ticker.strip().upper()` before calling in.

The tracked set is the union of watchlist tickers and position tickers (PLAN.md review item 7). The watchlist route calls `remove_ticker` only when the user holds no position in that ticker.

## 6. Factory

```python
# factory.py
import os
from .cache import PriceCache
from .source import MarketDataSource

def create_market_source(cache: PriceCache) -> MarketDataSource:
    api_key = os.getenv("MASSIVE_API_KEY", "").strip()
    if api_key:
        from .massive import MassiveDataSource
        return MassiveDataSource(cache, api_key,
                                 poll_seconds=float(os.getenv("MASSIVE_POLL_SECONDS", "15")))
    from .simulator import SimulatorDataSource
    return SimulatorDataSource(cache)
```

## 7. Massive implementation

```python
# massive.py
import asyncio
import logging
from datetime import date, timedelta

from massive import RESTClient
from massive.exceptions import BadResponse

from .cache import PriceCache
from .source import MarketDataSource

log = logging.getLogger(__name__)
EOD_REFRESH_SECONDS = 3600


class MassiveDataSource(MarketDataSource):
    def __init__(self, cache: PriceCache, api_key: str, poll_seconds: float = 15) -> None:
        super().__init__(cache)
        self.client = RESTClient(api_key=api_key)
        self.poll_seconds = poll_seconds
        self.tickers: set[str] = set()
        self.eod_mode = False                 # True on the free plan (no snapshot access)
        self._eod: dict[str, tuple[float, float]] = {}   # ticker -> (close, prev_close)
        self._task: asyncio.Task | None = None

    async def start(self, tickers: list[str]) -> None:
        self.tickers = set(tickers)
        try:
            await self._poll_snapshot()
        except BadResponse as e:
            if "NOT_AUTHORIZED" not in str(e):
                raise
            log.info("Massive plan has no snapshot access; using end-of-day prices")
            self.eod_mode = True
            await self._poll_eod()
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()

    async def add_ticker(self, ticker: str) -> bool:
        if self.eod_mode:
            if ticker not in self._eod:
                return False
            self.tickers.add(ticker)
            self._write_eod(ticker)
            return True
        try:
            snap = await asyncio.to_thread(self.client.get_snapshot_ticker, "stocks", ticker)
        except BadResponse:
            return False
        if not snap or not self._write_snapshot(snap):
            return False
        self.tickers.add(ticker)
        return True

    def remove_ticker(self, ticker: str) -> None:
        self.tickers.discard(ticker)
        self.cache.remove(ticker)

    async def _run(self) -> None:
        interval = EOD_REFRESH_SECONDS if self.eod_mode else self.poll_seconds
        while True:
            await asyncio.sleep(interval)
            try:
                await (self._poll_eod() if self.eod_mode else self._poll_snapshot())
            except Exception:
                log.exception("Massive poll failed; keeping last prices")

    async def _poll_snapshot(self) -> None:
        if not self.tickers:
            return
        snaps = await asyncio.to_thread(
            self.client.get_snapshot_all, "stocks", tickers=sorted(self.tickers))
        for snap in snaps:
            self._write_snapshot(snap)

    def _write_snapshot(self, snap) -> bool:
        prev_close = snap.prev_day.close if snap.prev_day else None
        price = ((snap.last_trade.price if snap.last_trade else None)
                 or (snap.min.close if snap.min else None)
                 or (snap.day.close if snap.day else None)
                 or prev_close)
        if not price:
            return False
        ts = snap.updated / 1e9 if snap.updated else None   # nanoseconds -> seconds
        self.cache.update(snap.ticker, price, open_price=prev_close, timestamp=ts)
        return True

    async def _poll_eod(self) -> None:
        self._eod = await asyncio.to_thread(self._fetch_eod)
        for ticker in self.tickers:
            self._write_eod(ticker)

    def _write_eod(self, ticker: str) -> None:
        if ticker in self._eod:
            close, prev_close = self._eod[ticker]
            self.cache.update(ticker, close, open_price=prev_close)

    def _fetch_eod(self) -> dict[str, tuple[float, float]]:
        """Closes for the whole market from the two most recent trading days."""
        days: list[dict[str, float]] = []
        d = date.today() - timedelta(days=1)
        while len(days) < 2:
            bars = self.client.get_grouped_daily_aggs(d.isoformat(), adjusted=True)
            if bars:
                days.append({b.ticker: b.close for b in bars})
            d -= timedelta(days=1)
        latest, prior = days
        return {t: (c, prior.get(t, c)) for t, c in latest.items()}
```

Notes:

- EOD mode keeps the whole market's closes in `_eod`, about 10k floats. Adding a ticker then needs no API call, which matters with a 5/minute budget.
- The start-up fetch in EOD mode costs 2 to 4 calls (two trading days plus any skipped weekend). This fits the free tier.
- `MASSIVE_POLL_SECONDS` defaults to 15 to match PLAN.md. Starter and higher plans have no rate limit, so 2 to 5 seconds works there.

## 8. Wiring into FastAPI

```python
# main.py (excerpt)
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.market import PriceCache, create_market_source

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    app.state.prices = PriceCache()
    app.state.market = create_market_source(app.state.prices)
    await app.state.market.start(tracked_tickers())   # watchlist + held positions
    yield
    await app.state.market.stop()

app = FastAPI(lifespan=lifespan)
```

## 9. SSE consumer

One batched event per tick, sent only when the cache has changed (PLAN.md review item 12):

```python
import asyncio, json
from fastapi import Request
from fastapi.responses import StreamingResponse

@app.get("/api/stream/prices")
async def stream_prices(request: Request):
    cache: PriceCache = request.app.state.prices

    async def events():
        last_version = -1
        while not await request.is_disconnected():
            if cache.version != last_version:
                last_version = cache.version
                payload = [u.to_dict() for u in cache.all().values()]
                yield f"data: {json.dumps(payload)}\n\n"
            await asyncio.sleep(0.5)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})
```

Event payload:

```json
[
  {"ticker": "AAPL", "price": 191.42, "previous_price": 191.30, "open_price": 190.00,
   "timestamp": 1764424800.5, "change_percent": 0.75, "direction": "up"}
]
```

## 10. Other consumers

- **Trade execution:** `price = cache.get_price(ticker)`. If it is `None`, return 400 "No price available for {ticker}" (PLAN.md review item 8).
- **Watchlist POST:** `if not await market.add_ticker(t): raise HTTPException(400, "Unknown ticker")`.
- **Portfolio, snapshots and LLM context:** read `cache.get_price` for each position.

## 11. Unit tests (pytest, `backend/tests/market/`)

| Test | Checks |
|---|---|
| `test_cache.py` | `previous_price` follows the earlier value; `open_price` stays the same across updates; `version` increments; `remove` |
| `test_models.py` | `direction` returns up/down/flat; `change_percent`; `to_dict` rounding and keys |
| `test_factory.py` | Empty, whitespace or missing key gives the simulator; a set key gives `MassiveDataSource` (`monkeypatch.setenv`) |
| `test_massive.py` | Uses a fake `client` object with no network calls. Snapshot parsing and the price fallback chain; 403 at start switches to EOD mode; EOD walks past empty days; `add_ticker` returns False for unknown tickers; a poll exception keeps the last prices |
| `test_interface.py` | Parametrised over both sources (Massive with the fake client): after `start`, every ticker is in the cache; `add_ticker` and `remove_ticker` contract |

Use `pytest-asyncio` for the async tests.
