"""FinAlly FastAPI application: lifespan, routers and static frontend."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR.parent / ".env", override=False)

from app import db  # noqa: E402
from app.api.routes import router as api_router  # noqa: E402
from app.llm import router as llm_router  # noqa: E402
from app.market import PriceCache, create_market_source  # noqa: E402
from app.portfolio import service  # noqa: E402

log = logging.getLogger(__name__)

SNAPSHOT_SECONDS = float(os.getenv("SNAPSHOT_SECONDS", "30"))


def static_dir() -> Path:
    return Path(os.getenv("STATIC_DIR", str(BACKEND_DIR.parent / "static")))


async def snapshot_loop(cache: PriceCache, interval: float = SNAPSHOT_SECONDS) -> None:
    while True:
        await asyncio.sleep(interval)
        try:
            service.record_snapshot(cache)
        except Exception:
            log.exception("Portfolio snapshot failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    app.state.prices = PriceCache()
    app.state.market = create_market_source(app.state.prices)
    await app.state.market.start(db.tracked_tickers())
    service.record_snapshot(app.state.prices)
    snapshots = asyncio.create_task(snapshot_loop(app.state.prices), name="portfolio-snapshots")
    try:
        yield
    finally:
        snapshots.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await snapshots
        await app.state.market.stop()


app = FastAPI(title="FinAlly", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Bad input is a 400 with a single string detail, like every other error."""
    parts = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", ()) if x != "body")
        parts.append(f"{loc}: {err.get('msg')}" if loc else str(err.get("msg")))
    return JSONResponse(status_code=400, content={"detail": "Invalid request: " + "; ".join(parts)})


app.include_router(api_router)
app.include_router(llm_router)

if static_dir().is_dir():
    app.mount("/", StaticFiles(directory=static_dir(), html=True), name="static")
