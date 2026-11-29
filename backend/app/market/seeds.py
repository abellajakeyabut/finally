from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Seed:
    price: float
    sigma: float            # annualised volatility
    sector: str | None      # None = market factor only


# Approximate price levels: realism matters, accuracy does not.
SEEDS: dict[str, Seed] = {
    "AAPL":  Seed(190.0, 0.25, "tech"),
    "GOOGL": Seed(175.0, 0.28, "tech"),
    "MSFT":  Seed(420.0, 0.24, "tech"),
    "AMZN":  Seed(185.0, 0.30, "tech"),
    "META":  Seed(550.0, 0.35, "tech"),
    "NVDA":  Seed(140.0, 0.50, "tech"),
    "NFLX":  Seed(110.0, 0.35, "tech"),
    "TSLA":  Seed(250.0, 0.55, "auto"),
    "JPM":   Seed(200.0, 0.20, "finance"),
    "V":     Seed(280.0, 0.18, "finance"),
}


def seed_for(ticker: str) -> Seed:
    """Table entry for known tickers; otherwise a stable seed derived from the
    symbol, so 'PYPL' always starts at the same price in every session."""
    if ticker in SEEDS:
        return SEEDS[ticker]
    rng = random.Random(f"finally-seed:{ticker}")   # str seeds are deterministic
    return Seed(
        price=round(rng.uniform(20.0, 400.0), 2),
        sigma=round(rng.uniform(0.25, 0.45), 2),
        sector=None,
    )
