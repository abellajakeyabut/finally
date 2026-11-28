# Market Simulator

The approach and code structure for `SimulatorDataSource`, the default market data source when `MASSIVE_API_KEY` is not set. It implements the `MarketDataSource` interface in `MARKET_INTERFACE.md` and writes to the shared `PriceCache`.

Goals: prices that look real and move visibly every 500ms, tech stocks that move together, an occasional dramatic jump, no external dependencies, and results that can be reproduced in tests.

## 1. Model

### Geometric Brownian motion

Each ticker follows GBM, stepped with the exact log-normal update. Prices therefore stay positive:

```
S(t+dt) = S(t) * exp((mu - sigma^2 / 2) * dt + sigma * sqrt(dt) * Z)
```

- `mu`: annual drift (default 0.05)
- `sigma`: annual volatility, per ticker (0.18 to 0.55)
- `Z`: a correlated standard normal shock (see below)
- `dt`: the fraction of a trading year that one tick represents

### Time scale

At real time, one 500ms tick is `0.5 / (252 * 6.5 * 3600)` of a year. Per-tick moves would be about 0.01%, too small to see. Instead, **each tick simulates one trading minute**:

```
dt = 1 / (252 * 390)          # about 1.02e-5
```

For `sigma = 0.30`, the per-tick standard deviation is `0.30 * sqrt(dt)`, about 0.096%. On a $190 stock that is roughly 18 cents, enough to flash the UI on most ticks while staying believable. Over a 10-minute session (1,200 ticks) a typical stock drifts about 3%.

### Correlation: a market factor plus a sector factor

There is no covariance matrix and no Cholesky decomposition. Each tick draws one market shock `M`, one shock `F_s` per sector and one idiosyncratic shock `e_i` per ticker, all independent standard normals:

```
Z_i = sqrt(w_m) * M + sqrt(w_s) * F_sector(i) + sqrt(1 - w_m - w_s) * e_i
```

With `w_m = 0.35` and `w_s = 0.30`, each `Z_i` remains standard normal. The implied correlations are:

| Pair | Correlation |
|---|---|
| Same sector (AAPL and MSFT) | `w_m + w_s` = 0.65 |
| Different sectors (AAPL and JPM) | `w_m` = 0.35 |
| A ticker with no sector (user-added) | `w_m` = 0.35 with everything |

### Random events

On each tick, each ticker has probability `EVENT_PROB = 0.0008` of an event: a sudden move of 2% to 5%, up or down with equal chance, multiplied into the price on top of the GBM step. With 10 tickers at 2 ticks per second, that is roughly one event every minute somewhere on the board.

### Daily change baseline

`open_price` is the seed price at simulator start, so "daily change %" means "since the session began". It is passed to the cache on the first write and the cache keeps it.

## 2. Seed data

```python
# seeds.py
from dataclasses import dataclass

@dataclass(frozen=True)
class Seed:
    price: float
    sigma: float
    sector: str | None

# Approximate levels; realism matters, accuracy does not.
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
    """Known tickers use the table. Unknown ones get a stable seed derived from the symbol."""
    if ticker in SEEDS:
        return SEEDS[ticker]
    import random
    rng = random.Random(ticker)          # the same ticker always gets the same seed
    return Seed(round(rng.uniform(20, 400), 2), round(rng.uniform(0.25, 0.45), 2), None)
```

This answers PLAN.md review item 9: any well-formed symbol is accepted. `add_ticker` returns `False` only for symbols that do not match `^[A-Z][A-Z.]{0,9}$`.

## 3. Implementation

```python
# simulator.py
import asyncio
import math
import random
import re
import time

from .cache import PriceCache
from .seeds import seed_for
from .source import MarketDataSource

TICK_SECONDS = 0.5
DT = 1 / (252 * 390)           # one trading minute per tick
MU = 0.05
W_MARKET = 0.35
W_SECTOR = 0.30
EVENT_PROB = 0.0008
EVENT_MIN, EVENT_MAX = 0.02, 0.05
TICKER_RE = re.compile(r"^[A-Z][A-Z.]{0,9}$")


class SimulatorDataSource(MarketDataSource):
    def __init__(self, cache: PriceCache, rng: random.Random | None = None) -> None:
        super().__init__(cache)
        self.rng = rng or random.Random()
        self.prices: dict[str, float] = {}
        self._task: asyncio.Task | None = None

    async def start(self, tickers: list[str]) -> None:
        for t in tickers:
            await self.add_ticker(t)
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()

    async def add_ticker(self, ticker: str) -> bool:
        if not TICKER_RE.match(ticker):
            return False
        if ticker not in self.prices:
            price = seed_for(ticker).price
            self.prices[ticker] = price
            self.cache.update(ticker, price, open_price=price)
        return True

    def remove_ticker(self, ticker: str) -> None:
        self.prices.pop(ticker, None)
        self.cache.remove(ticker)

    async def _run(self) -> None:
        while True:
            await asyncio.sleep(TICK_SECONDS)
            self.step()

    def step(self) -> None:
        """Advance every ticker by one tick. Synchronous, so tests can call it directly."""
        gauss = self.rng.gauss
        market = gauss(0, 1)
        sectors: dict[str | None, float] = {}
        now = time.time()

        for ticker, price in self.prices.items():
            seed = seed_for(ticker)
            if seed.sector is None:
                sector_shock, w_s = 0.0, 0.0
            else:
                sector_shock = sectors.setdefault(seed.sector, gauss(0, 1))
                w_s = W_SECTOR
            z = (math.sqrt(W_MARKET) * market
                 + math.sqrt(w_s) * sector_shock
                 + math.sqrt(1 - W_MARKET - w_s) * gauss(0, 1))

            sigma = seed.sigma
            price *= math.exp((MU - sigma**2 / 2) * DT + sigma * math.sqrt(DT) * z)

            if self.rng.random() < EVENT_PROB:
                move = self.rng.uniform(EVENT_MIN, EVENT_MAX)
                price *= 1 + move if self.rng.random() < 0.5 else 1 - move

            self.prices[ticker] = price
            self.cache.update(ticker, price, timestamp=now)
```

Design notes:

- `step()` is pure apart from writing to the cache and has no `await`. Tests call it in a loop with a seeded `random.Random`, with no event loop or sleeping.
- The simulator keeps full-precision prices. Rounding to cents happens only in `PriceUpdate.to_dict()`.
- `seed_for` is cheap (a dict lookup for known tickers, a tiny RNG for unknown ones), so it is called on every tick rather than cached. If profiling ever shows a cost, store the `Seed` in `self.prices` next to the price.
- There is no mean reversion and no market hours. The simulator runs around the clock and prices wander freely. That is fine for a demo session.
- The standard library `random` is enough. NumPy is not needed for ten tickers.

## 4. Configuration

The constants sit at the top of `simulator.py`. None are exposed as environment variables (keep it simple). The values to tune if the demo feels too calm or too wild:

| Constant | Effect |
|---|---|
| `DT` | Overall speed of price movement. Double it for about 1.4x larger moves. |
| `W_MARKET`, `W_SECTOR` | How strongly tickers move together. `W_MARKET + W_SECTOR` must be below 1. |
| `EVENT_PROB` | How often jumps happen |
| `EVENT_MIN`, `EVENT_MAX` | Size of the jumps |

## 5. Unit tests (`backend/tests/market/test_simulator.py`)

Use `SimulatorDataSource(PriceCache(), rng=random.Random(42))` throughout.

| Test | Checks |
|---|---|
| Start seeds the cache | After `start(["AAPL","MSFT"])`, the cache has both tickers at their seed prices with `open_price == price` |
| Prices stay positive | 10,000 `step()` calls; every price is above 0 |
| Prices move | After one `step()`, at least one ticker's price has changed |
| Volatility is about right | With events off (monkeypatch `EVENT_PROB = 0`), the std of AAPL's log returns over 20,000 steps is within 5% of `0.25 * sqrt(DT)` |
| Correlation structure | With events off, AAPL/MSFT return correlation is about 0.65 and AAPL/JPM about 0.35 (tolerance ±0.05 over 20,000 steps) |
| Events fire | With `EVENT_PROB = 1`, every one-step return is at least 2% in absolute value (minus a small GBM margin) |
| Deterministic | Two simulators with `Random(42)` produce identical price paths |
| Unknown ticker | `add_ticker("PYPL")` returns True with a price between 20 and 400; the same symbol gets the same seed every time |
| Invalid ticker | `add_ticker("123")` and `add_ticker("")` return False |
| Remove | `remove_ticker("AAPL")` drops it from `prices` and from the cache; later steps do not write it back |
| Open price fixed | After many steps, `cache.get("AAPL").open_price` still equals the seed price |
| Background task | `start` followed by `asyncio.sleep(1.1)` moves `cache.version` forward by at least 2 ticks; `stop` cancels the task |
