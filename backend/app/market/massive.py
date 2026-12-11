"""Market data from the Massive (formerly Polygon.io) REST API.

Used when MASSIVE_API_KEY is set. See planning/MASSIVE_API.md.

Two modes, chosen at start-up:

- Snapshot mode (paid plans): poll the full-market snapshot endpoint for all
  tracked tickers in one call every ``poll_seconds``.
- EOD mode (free plan, which gets 403 NOT_AUTHORIZED on snapshots): load the
  last two daily closes for the whole market from grouped daily bars, then
  refresh once an hour.
"""

import asyncio
import logging
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from massive.exceptions import BadResponse

from .cache import PriceCache
from .source import MarketDataSource

log = logging.getLogger(__name__)

EOD_REFRESH_SECONDS = 3600
MAX_EOD_LOOKBACK_DAYS = 10  # covers long weekends plus holidays
PROBE_TICKER = "AAPL"  # used for mode detection when no tickers are tracked yet


def is_not_authorized(exc: BaseException) -> bool:
    """True when Massive rejected the call because the plan lacks access (HTTP 403)."""
    return isinstance(exc, BadResponse) and "NOT_AUTHORIZED" in str(exc).upper()


def snapshot_price(snap: Any) -> float | None:
    """Price to publish from a snapshot: the first non-zero of
    last trade, minute close, day close, previous close."""
    candidates = (
        snap.last_trade.price if snap.last_trade else None,
        snap.min.close if snap.min else None,
        snap.day.close if snap.day else None,
        snap.prev_day.close if snap.prev_day else None,
    )
    for value in candidates:
        if value:
            return float(value)
    return None


class MassiveDataSource(MarketDataSource):
    def __init__(
        self,
        cache: PriceCache,
        api_key: str,
        poll_seconds: float = 15,
        client: Any | None = None,
        today: Callable[[], date] = date.today,
    ) -> None:
        super().__init__(cache)
        if client is None:
            from massive import RESTClient

            client = RESTClient(api_key=api_key)
        self.client = client
        self.poll_seconds = poll_seconds
        self.tickers: set[str] = set()
        self.eod_mode = False  # True on the free plan (no snapshot access)
        self._eod: dict[str, tuple[float, float]] = {}  # ticker -> (close, prev_close)
        self._today = today

    # ---- lifecycle -------------------------------------------------------

    async def start(self, tickers: list[str]) -> None:
        self.tickers = set(tickers)
        try:
            await self._poll_snapshot(probe=True)
        except BadResponse as e:
            if not is_not_authorized(e):
                log.exception("Massive snapshot failed at start-up; will retry in background")
            else:
                log.info("Massive plan has no snapshot access; using end-of-day prices")
                self.eod_mode = True
                try:
                    await self._poll_eod()
                except Exception:
                    log.exception("Massive end-of-day fetch failed at start-up; will retry")
        except Exception:
            log.exception("Massive snapshot failed at start-up; will retry in background")
        if not self.running:
            self._task = asyncio.create_task(self._run(), name="market-massive")

    @property
    def interval(self) -> float:
        return EOD_REFRESH_SECONDS if self.eod_mode else self.poll_seconds

    async def _run(self) -> None:
        while True:
            await asyncio.sleep(self.interval)
            try:
                await self.poll_once()
            except Exception:
                log.exception("Massive poll failed; keeping last prices")

    async def poll_once(self) -> None:
        if self.eod_mode:
            await self._poll_eod()
        else:
            await self._poll_snapshot()

    # ---- ticker management -----------------------------------------------

    async def add_ticker(self, ticker: str) -> bool:
        if ticker in self.tickers and ticker in self.cache:
            return True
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
        except Exception:
            log.exception("Massive lookup for %s failed", ticker)
            return False
        if not snap or getattr(snap, "ticker", None) not in (None, ticker):
            return False
        self.tickers.add(ticker)
        if not self._write_snapshot(snap, ticker):
            self.tickers.discard(ticker)
            return False
        return True

    def remove_ticker(self, ticker: str) -> None:
        self.tickers.discard(ticker)
        self.cache.remove(ticker)

    # ---- snapshot mode ---------------------------------------------------

    async def _poll_snapshot(self, probe: bool = False) -> None:
        tickers = sorted(self.tickers)
        if not tickers:
            if not probe:
                return
            tickers = [PROBE_TICKER]  # still detect the plan's mode
        snaps = await asyncio.to_thread(self.client.get_snapshot_all, "stocks", tickers=tickers)
        for snap in snaps or []:
            self._write_snapshot(snap)

    def _write_snapshot(self, snap: Any, ticker: str | None = None) -> bool:
        ticker = snap.ticker or ticker
        # A ticker removed while the request was in flight must not be written back.
        if ticker not in self.tickers:
            return False
        price = snapshot_price(snap)
        if not price:
            return False
        prev_close = snap.prev_day.close if snap.prev_day else None
        ts = snap.updated / 1e9 if snap.updated else None  # nanoseconds -> seconds
        self.cache.update(ticker, price, open_price=prev_close or None, timestamp=ts)
        return True

    # ---- end-of-day mode -------------------------------------------------

    async def _poll_eod(self) -> None:
        self._eod = await asyncio.to_thread(self._fetch_eod)
        for ticker in sorted(self.tickers):
            self._write_eod(ticker)

    def _write_eod(self, ticker: str) -> None:
        if ticker in self._eod:
            close, prev_close = self._eod[ticker]
            self.cache.update(ticker, close, open_price=prev_close)

    def _fetch_eod(self) -> dict[str, tuple[float, float]]:
        """Closes for the whole market from the two most recent trading days."""
        days: list[dict[str, float]] = []
        d = self._today() - timedelta(days=1)
        for _ in range(MAX_EOD_LOOKBACK_DAYS):
            bars = self.client.get_grouped_daily_aggs(d.isoformat(), adjusted=True)
            if bars:
                days.append({b.ticker: b.close for b in bars if b.ticker and b.close})
                if len(days) == 2:
                    break
            d -= timedelta(days=1)
        if not days:
            raise RuntimeError(f"No grouped daily bars in the last {MAX_EOD_LOOKBACK_DAYS} days")
        latest = days[0]
        prior = days[1] if len(days) > 1 else {}
        return {t: (c, prior.get(t, c)) for t, c in latest.items()}
