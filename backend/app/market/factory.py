from __future__ import annotations

import logging
import os
import random
from collections.abc import Mapping

from .cache import PriceCache
from .source import MarketDataAuthError, MarketDataSource

log = logging.getLogger(__name__)


def _float_env(env: Mapping[str, str], name: str, default: float) -> float:
    raw = (env.get(name) or "").strip()
    try:
        return float(raw) if raw else default
    except ValueError:
        log.warning("%s=%r is not a number; using %s", name, raw, default)
        return default


def create_market_source(cache: PriceCache, env: Mapping[str, str] | None = None) -> MarketDataSource:
    """MASSIVE_API_KEY set and non-empty -> Massive, otherwise the simulator."""
    env = os.environ if env is None else env
    api_key = (env.get("MASSIVE_API_KEY") or "").strip()

    if api_key:
        from .massive import MassiveDataSource     # lazy: keeps simulator start fast
        return MassiveDataSource(
            cache, api_key, poll_seconds=_float_env(env, "MASSIVE_POLL_SECONDS", 15.0)
        )

    from .simulator import SimulatorDataSource
    seed = (env.get("SIMULATOR_SEED") or "").strip()
    rng = random.Random(int(seed)) if seed.lstrip("-").isdigit() else None
    return SimulatorDataSource(cache, rng=rng)


async def start_market_source(
    cache: PriceCache, tickers: list[str], env: Mapping[str, str] | None = None
) -> MarketDataSource:
    """Create and start the configured source. A rejected Massive key must not
    take the whole app down, so it logs loudly and falls back to the simulator."""
    source = create_market_source(cache, env)
    try:
        await source.start(tickers)
    except MarketDataAuthError:
        log.error("MASSIVE_API_KEY was rejected; falling back to the simulator")
        await source.stop()
        cache.clear()
        from .simulator import SimulatorDataSource
        source = SimulatorDataSource(cache)
        await source.start(tickers)
    return source
