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
    survives its retries."""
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
