"""Live terminal demo of the market data layer (app/market).

Run from backend/:

    uv run market_demo.py                     # live table until Ctrl+C
    uv run market_demo.py tsla pypl           # your own tickers
    uv run market_demo.py --seconds 10        # stop after 10 s
    uv run market_demo.py --json --seconds 5  # print the SSE wire format instead

It uses the same pieces as the FastAPI app: start_market_source() picks Massive
when MASSIVE_API_KEY is set (in the env or the repo-root .env), otherwise the
simulator. SIMULATOR_SEED makes simulator runs reproducible.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sqlite3
import sys
import time
from collections import deque
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

# Same .env location as app/main.py: repo root = backend/..
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from rich.console import Console, Group  # noqa: E402
from rich.live import Live  # noqa: E402
from rich.panel import Panel  # noqa: E402
from rich.table import Table  # noqa: E402
from rich.text import Text  # noqa: E402

from app.market import (  # noqa: E402
    MarketDataError,
    MarketDataSource,
    PriceCache,
    PriceUpdate,
    is_valid_ticker,
    normalize_ticker,
    release_if_untracked,
    start_market_source,
    tracked_tickers,
)
from app.market.tracking import DEFAULT_USER  # noqa: E402

# Mirrors DEFAULT_TICKERS in app/main.py.
DEFAULT_TICKERS = ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"]
HELD_POSITION = ("AAPL", 10.0)   # a position keeps AAPL streaming after it leaves the watchlist
REFRESH_SECONDS = 0.25
SPARK_LEN = 20
SPARK_CHARS = "▁▂▃▄▅▆▇█"
JUMP_THRESHOLD = 0.015           # log single-tick moves bigger than 1.5%

console = Console()


# -- in-memory DB for tracking.py -------------------------------------------

def make_db(tickers: list[str]) -> sqlite3.Connection:
    """Just enough of the real schema for tracked_tickers/release_if_untracked."""
    conn = sqlite3.connect(":memory:")
    conn.executescript(
        """
        CREATE TABLE watchlist (user_id TEXT, ticker TEXT, PRIMARY KEY (user_id, ticker));
        CREATE TABLE positions (user_id TEXT, ticker TEXT, quantity REAL, PRIMARY KEY (user_id, ticker));
        """
    )
    conn.executemany("INSERT INTO watchlist VALUES (?, ?)", [(DEFAULT_USER, t) for t in tickers])
    if HELD_POSITION[0] in tickers:
        conn.execute("INSERT INTO positions VALUES (?, ?, ?)", (DEFAULT_USER, *HELD_POSITION))
    return conn


# -- demo state ---------------------------------------------------------------

class Demo:
    def __init__(self, market: MarketDataSource, cache: PriceCache, conn: sqlite3.Connection) -> None:
        self.market = market
        self.cache = cache
        self.conn = conn
        self.started = time.monotonic()
        self.events: deque[str] = deque(maxlen=6)
        self.history: dict[str, deque[float]] = {}
        self.last_version = -1
        self.ticks = 0

    def log(self, msg: str) -> None:
        self.events.append(f"[dim]{datetime.now():%H:%M:%S}[/] {msg}")

    def elapsed(self) -> float:
        return time.monotonic() - self.started

    def poll(self) -> bool:
        """Record new prices if the cache changed. Returns True when it did."""
        if self.cache.version == self.last_version:
            return False
        self.last_version = self.cache.version
        self.ticks += 1
        for q in self.cache.snapshot():
            hist = self.history.setdefault(q.ticker, deque(maxlen=SPARK_LEN))
            if not hist or hist[-1] != q.price:
                hist.append(q.price)
            if q.previous_price and abs(q.price / q.previous_price - 1) > JUMP_THRESHOLD:
                pct = (q.price / q.previous_price - 1) * 100
                colour = "green" if pct > 0 else "red"
                self.log(f"[bold {colour}]jump[/] {q.ticker} {pct:+.2f}% in one tick")
        # Drop history for tickers the source released.
        for t in set(self.history) - self.cache.tickers():
            del self.history[t]
        return True

    # -- scripted watchlist changes (simulator only) -------------------------

    async def add(self, raw: str) -> None:
        ticker = normalize_ticker(raw)
        if not is_valid_ticker(ticker):
            self.log(f"[yellow]rejected[/] {raw!r}: is_valid_ticker() says no")
            return
        try:
            ok = await self.market.add_ticker(ticker)
        except MarketDataError as err:
            self.log(f"[red]add {ticker} failed[/]: {err}")
            return
        if ok:
            self.conn.execute("INSERT OR IGNORE INTO watchlist VALUES (?, ?)", (DEFAULT_USER, ticker))
            q = self.cache.get(ticker)
            self.log(f"[cyan]added[/] {ticker} at {q.price:.2f}" if q else f"[cyan]added[/] {ticker}")
        else:
            self.log(f"[yellow]{ticker} unknown to {self.market.name}[/]")

    def remove(self, ticker: str) -> None:
        self.conn.execute("DELETE FROM watchlist WHERE user_id = ? AND ticker = ?", (DEFAULT_USER, ticker))
        if release_if_untracked(self.market, self.conn, ticker):
            self.log(f"[magenta]removed[/] {ticker} from watchlist -> released, stops streaming")
        else:
            self.log(f"[magenta]removed[/] {ticker} from watchlist -> still held as a position, keeps streaming")

    async def run_script(self) -> None:
        steps = [
            (8, lambda: self.add("pypl")),
            (16, lambda: self.add("NOTREAL1")),
            (24, lambda: self.remove("NFLX")),
            (32, lambda: self.remove("AAPL")),
            (40, lambda: self.add("nflx")),
        ]
        for at, action in steps:
            await asyncio.sleep(max(0.0, at - self.elapsed()))
            result = action()
            if asyncio.iscoroutine(result):
                await result
        self.log(f"[dim]script done; tracked via DB: {', '.join(tracked_tickers(self.conn))}[/]")

    # -- rendering ------------------------------------------------------------

    def render(self) -> Group:
        header = Text.assemble(
            ("source ", "dim"), (self.market.name, "bold cyan"),
            ("   tickers ", "dim"), (str(len(self.cache)), "bold"),
            ("   elapsed ", "dim"), (f"{self.elapsed():5.1f}s", "bold"),
            ("   cache version ", "dim"), (str(self.cache.version), "bold"),
            ("   updates seen ", "dim"), (str(self.ticks), "bold"),
        )

        table = Table(expand=True, header_style="bold", box=None, padding=(0, 1))
        table.add_column("Ticker", no_wrap=True, style="bold")
        table.add_column("Price", no_wrap=True, justify="right")
        table.add_column("Tick", no_wrap=True, justify="right")
        table.add_column("Change", no_wrap=True, justify="right")
        table.add_column("Change %", no_wrap=True, justify="right")
        table.add_column("Session", no_wrap=True, overflow="crop", ratio=1, min_width=8)
        table.add_column("Open", no_wrap=True, justify="right", style="dim")
        table.add_column("Updated", no_wrap=True, justify="right", style="dim")
        for q in self.cache.snapshot():
            table.add_row(*self._row(q))

        events = Text.from_markup("\n".join(self.events) or "[dim]waiting for events...[/]")
        return Group(
            Panel(header, title="FinAlly market data demo", subtitle="Ctrl+C to quit"),
            table,
            Panel(events, title="events", border_style="dim"),
        )

    def _row(self, q: PriceUpdate) -> list[Text | str]:
        flash = {"up": "bold black on green", "down": "bold white on red"}.get(q.direction, "")
        arrow = {"up": "▲", "down": "▼"}.get(q.direction, " ")
        tick = q.price - q.previous_price
        day = "green" if q.change > 0 else "red" if q.change < 0 else ""
        return [
            q.ticker,
            Text(f"{q.price:,.2f}", style=flash),
            Text(f"{arrow} {tick:+.2f}", style=day if not flash else ("green" if tick > 0 else "red")),
            Text(f"{q.change:+,.2f}", style=day),
            Text(f"{q.change_percent:+.2f}%", style=day),
            Text(sparkline(self.history.get(q.ticker, ())), style=day or "white"),
            f"{q.open_price:,.2f}",
            f"{datetime.fromtimestamp(q.timestamp):%H:%M:%S}",
        ]


def sparkline(values) -> str:
    values = list(values)
    if len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    span = hi - lo or 1.0
    return "".join(SPARK_CHARS[int((v - lo) / span * (len(SPARK_CHARS) - 1))] for v in values)


def summary(cache: PriceCache, source: str) -> None:
    quotes = cache.snapshot()
    if not quotes:
        return
    best = max(quotes, key=lambda q: q.change_percent)
    worst = min(quotes, key=lambda q: q.change_percent)
    console.print(
        f"\n[bold]{source}[/]: {len(quotes)} tickers.  "
        f"Best [green]{best.ticker} {best.change_percent:+.2f}%[/]   "
        f"Worst [red]{worst.ticker} {worst.change_percent:+.2f}%[/]"
    )


# -- main -------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Live demo of the FinAlly market data layer.")
    p.add_argument("tickers", nargs="*", help="tickers to stream (default: the app's default watchlist)")
    p.add_argument("--seconds", type=float, default=None, help="stop after N seconds (default: run until Ctrl+C)")
    p.add_argument("--json", action="store_true", help="print one SSE-format JSON array per update instead of the table")
    p.add_argument("--no-script", action="store_true", help="skip the scripted add/remove ticker events")
    return p.parse_args()


def pick_tickers(raw: list[str]) -> tuple[list[str], list[str]]:
    if not raw:
        return DEFAULT_TICKERS, []
    good, bad = [], []
    for r in raw:
        t = normalize_ticker(r)
        (good if is_valid_ticker(t) else bad).append(t if is_valid_ticker(t) else r)
    return list(dict.fromkeys(good)), bad


async def main(args: argparse.Namespace) -> None:
    wanted, rejected = pick_tickers(args.tickers)
    if not wanted:
        console.print(f"[red]No valid tickers in {rejected}[/]")
        return

    conn = make_db(wanted)
    cache = PriceCache()
    market = await start_market_source(cache, tracked_tickers(conn))
    demo = Demo(market, cache, conn)
    for r in rejected:
        demo.log(f"[yellow]rejected[/] {r!r}: is_valid_ticker() says no")
    demo.log(f"started [bold]{market.name}[/] with {len(cache)} tickers from tracked_tickers()")

    script = None
    if market.name == "simulator" and not args.no_script and not args.tickers:
        script = asyncio.create_task(demo.run_script())

    def done() -> bool:
        return args.seconds is not None and demo.elapsed() >= args.seconds

    try:
        if args.json:
            while not done():
                if demo.poll():
                    try:
                        print(json.dumps([q.to_dict() for q in cache.snapshot()], separators=(",", ":")), flush=True)
                    except OSError:          # stdout closed (e.g. piped into `head`)
                        sys.stdout = open(os.devnull, "w")
                        break
                await asyncio.sleep(REFRESH_SECONDS)
        else:
            with Live(demo.render(), console=console, refresh_per_second=8, screen=False) as live:
                while not done():
                    demo.poll()
                    live.update(demo.render())
                    await asyncio.sleep(REFRESH_SECONDS)
    except asyncio.CancelledError:
        pass
    finally:
        if script:
            script.cancel()
        await market.stop()
        conn.close()
        if not args.json:
            summary(cache, market.name)


if __name__ == "__main__":
    try:
        asyncio.run(main(parse_args()))
    except KeyboardInterrupt:
        pass
    sys.exit(0)
