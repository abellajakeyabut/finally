"""FastAPI app. Currently wires up only the market data layer; the DB-backed
watchlist/portfolio routes are owned by other modules."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request

# Load .env before anything reads os.environ. Repo root = backend/..
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from app.market import PriceCache, start_market_source  # noqa: E402
from app.routes import stream  # noqa: E402

log = logging.getLogger("finally")

# Until the DB module exists, track the default watchlist from PLAN.md §7.
DEFAULT_TICKERS = ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    cache = PriceCache()
    market = await start_market_source(cache, DEFAULT_TICKERS)
    app.state.prices = cache
    app.state.market = market
    log.info("market data: %s, %d tickers", market.name, len(cache))
    try:
        yield
    finally:
        await market.stop()


app = FastAPI(title="FinAlly", lifespan=lifespan)
app.include_router(stream.router)


@app.get("/api/health")
async def health(request: Request):
    return {
        "status": "ok",
        "market_source": request.app.state.market.name,   # simulator | massive | massive-eod
        "tickers": len(request.app.state.prices),
    }
