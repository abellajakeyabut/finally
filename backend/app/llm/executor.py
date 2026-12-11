"""Run the actions from a ChatResponse: watchlist changes first, then trades."""

import logging

from app.market import MarketDataSource, PriceCache
from app.portfolio import service

from .schema import ChatResponse

log = logging.getLogger(__name__)


def _error_message(exc: Exception) -> str:
    detail = getattr(exc, "detail", None)  # HTTPException
    if isinstance(detail, str) and detail:
        return detail
    if exc.args and isinstance(exc.args[0], str):
        return exc.args[0]  # KeyError("x") would otherwise render as "'x'"
    return str(exc) or exc.__class__.__name__


async def execute_actions(
    response: ChatResponse, cache: PriceCache, market: MarketDataSource
) -> dict:
    """Execute every action independently and return the per-action results object."""
    watch_results: list[dict] = []
    for change in response.watchlist_changes:
        result = {"ticker": change.ticker, "action": change.action}
        try:
            if change.action == "add":
                await service.add_watch(cache, market, change.ticker)
            else:
                service.remove_watch(cache, market, change.ticker)
            result["status"] = "executed"
        except KeyError:
            result.update(status="failed", error="Not in watchlist")
        except Exception as e:
            log.info("LLM watchlist change failed: %s %s: %s", change.action, change.ticker, e)
            result.update(status="failed", error=_error_message(e))
        watch_results.append(result)

    trade_results: list[dict] = []
    for trade in response.trades:
        result = {"ticker": trade.ticker, "side": trade.side, "quantity": trade.quantity}
        try:
            body = service.place_trade(cache, trade.ticker, trade.side, trade.quantity, market)
            filled = body["trade"]
            result.update(status="executed", price=filled["price"], quantity=filled["quantity"])
        except Exception as e:
            log.info("LLM trade failed: %s %s %s: %s", trade.side, trade.quantity, trade.ticker, e)
            result.update(status="failed", error=_error_message(e))
        trade_results.append(result)

    return {"watchlist_changes": watch_results, "trades": trade_results}
