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
