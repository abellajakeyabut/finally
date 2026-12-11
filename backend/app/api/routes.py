"""REST and SSE routes. Shapes and status codes: DECISIONS.md section 4."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app import db
from app.db import TradeError
from app.market import PriceCache
from app.portfolio import service

router = APIRouter(prefix="/api")

SSE_INTERVAL = 0.5


class WatchRequest(BaseModel):
    ticker: str


class TradeRequest(BaseModel):
    ticker: str
    quantity: float
    side: str


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


async def price_events(cache: PriceCache, is_disconnected, interval: float = SSE_INTERVAL):
    """One batched SSE event per tick, only when the cache changed (MARKET_INTERFACE.md §9)."""
    last_version = -1
    yield "retry: 2000\n\n"
    while not await is_disconnected():
        if cache.version != last_version:
            last_version = cache.version
            payload = [u.to_dict() for u in cache.all().values()]
            yield f"data: {json.dumps(payload)}\n\n"
        await asyncio.sleep(interval)


@router.get("/stream/prices")
async def stream_prices(request: Request) -> StreamingResponse:
    return StreamingResponse(
        price_events(request.app.state.prices, request.is_disconnected),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/watchlist")
def get_watchlist(request: Request) -> list[dict]:
    return service.watchlist(request.app.state.prices)


@router.post("/watchlist", status_code=201)
async def post_watchlist(body: WatchRequest, request: Request) -> dict:
    try:
        return await service.add_watch(request.app.state.prices, request.app.state.market,
                                       body.ticker)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@router.delete("/watchlist/{ticker}", status_code=204)
def delete_watchlist(ticker: str, request: Request) -> Response:
    try:
        service.remove_watch(request.app.state.prices, request.app.state.market, ticker)
    except KeyError:
        raise HTTPException(404, "Not in watchlist") from None
    return Response(status_code=204)


@router.get("/portfolio")
def get_portfolio(request: Request) -> dict:
    return service.portfolio_summary(request.app.state.prices)


@router.post("/portfolio/trade")
def post_trade(body: TradeRequest, request: Request) -> dict:
    try:
        return service.place_trade(request.app.state.prices, body.ticker, body.side,
                                   body.quantity, market=request.app.state.market)
    except TradeError as e:
        raise HTTPException(400, str(e)) from None


@router.get("/portfolio/history")
def get_history() -> list[dict]:
    return db.get_snapshots(limit=2000)
