"""Pick the market data source from the environment."""

import logging
import os

from .cache import PriceCache
from .source import MarketDataSource

log = logging.getLogger(__name__)

DEFAULT_POLL_SECONDS = 15.0


def _poll_seconds() -> float:
    raw = os.getenv("MASSIVE_POLL_SECONDS", "").strip()
    if not raw:
        return DEFAULT_POLL_SECONDS
    try:
        value = float(raw)
    except ValueError:
        log.warning("Invalid MASSIVE_POLL_SECONDS=%r; using %s", raw, DEFAULT_POLL_SECONDS)
        return DEFAULT_POLL_SECONDS
    return value if value > 0 else DEFAULT_POLL_SECONDS


def create_market_source(cache: PriceCache) -> MarketDataSource:
    """MassiveDataSource when MASSIVE_API_KEY is set and non-empty, else the simulator."""
    api_key = os.getenv("MASSIVE_API_KEY", "").strip()
    if api_key:
        from .massive import MassiveDataSource

        log.info("Market data: Massive REST API")
        return MassiveDataSource(cache, api_key, poll_seconds=_poll_seconds())

    from .simulator import SimulatorDataSource

    log.info("Market data: built-in simulator")
    return SimulatorDataSource(cache)
