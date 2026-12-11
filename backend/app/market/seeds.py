"""Seed prices, volatilities and sectors for the simulator."""

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Seed:
    price: float
    sigma: float
    sector: str | None


# Approximate levels; realism matters, accuracy does not.
SEEDS: dict[str, Seed] = {
    "AAPL": Seed(190.0, 0.25, "tech"),
    "GOOGL": Seed(175.0, 0.28, "tech"),
    "MSFT": Seed(420.0, 0.24, "tech"),
    "AMZN": Seed(185.0, 0.30, "tech"),
    "META": Seed(550.0, 0.35, "tech"),
    "NVDA": Seed(140.0, 0.50, "tech"),
    "NFLX": Seed(110.0, 0.35, "tech"),
    "TSLA": Seed(250.0, 0.55, "auto"),
    "JPM": Seed(200.0, 0.20, "finance"),
    "V": Seed(280.0, 0.18, "finance"),
}

DEFAULT_TICKERS: list[str] = list(SEEDS)

_derived: dict[str, Seed] = {}


def seed_for(ticker: str) -> Seed:
    """Known tickers use the table. Unknown ones get a stable seed derived from the symbol."""
    seed = SEEDS.get(ticker) or _derived.get(ticker)
    if seed is None:
        rng = random.Random(ticker)  # the same ticker always gets the same seed
        seed = Seed(round(rng.uniform(20, 400), 2), round(rng.uniform(0.25, 0.45), 2), None)
        _derived[ticker] = seed
    return seed
