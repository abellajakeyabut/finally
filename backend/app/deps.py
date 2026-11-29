from fastapi import Request

from app.market import MarketDataSource, PriceCache


def get_cache(request: Request) -> PriceCache:
    return request.app.state.prices


def get_market(request: Request) -> MarketDataSource:
    return request.app.state.market
