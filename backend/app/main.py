"""FastAPI app. Currently wires up only the market data layer; the DB-backed
watchlist/portfolio routes are owned by other modules."""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles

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


def find_static_dir() -> Path | None:
    """The Next.js static export. STATIC_DIR wins; then backend/static (Docker);
    then frontend/out (local `npm run build`)."""
    backend_dir = Path(__file__).resolve().parents[1]
    candidates = [os.environ.get("STATIC_DIR"), backend_dir / "static", backend_dir.parent / "frontend" / "out"]
    for c in candidates:
        if c and (Path(c) / "index.html").is_file():
            return Path(c)
    return None


# Mounted last so every /api route above takes precedence.
_static = find_static_dir()
if _static:
    # Unknown /api paths get a JSON 404 instead of the frontend's HTML 404 page.
    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    async def api_not_found(path: str):
        raise HTTPException(status_code=404, detail=f"No API route for /api/{path}")

    app.mount("/", StaticFiles(directory=_static, html=True), name="frontend")
    log.info("serving frontend from %s", _static)
