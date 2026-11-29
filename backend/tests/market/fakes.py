from __future__ import annotations

from types import SimpleNamespace as NS

from massive.exceptions import BadResponse

NOT_AUTHORIZED = '{"status":"NOT_AUTHORIZED","message":"You are not entitled to this data."}'
BAD_KEY = '{"status":"ERROR","error":"Unknown API Key"}'
NOT_FOUND = '{"status":"NOT_FOUND","message":"Ticker not found."}'


def snap(ticker, *, last=None, minute=None, day=None, prev=None, updated=None):
    """Build an object shaped like massive's TickerSnapshot."""
    agg = lambda c: NS(close=c) if c is not None else None   # noqa: E731
    return NS(
        ticker=ticker,
        last_trade=NS(price=last) if last is not None else None,
        min=agg(minute),
        day=agg(day),
        prev_day=agg(prev),
        updated=updated,
    )


class FakeMassiveClient:
    def __init__(self, snapshots=None, grouped=None, snapshot_error=None):
        self.snapshots: dict = dict(snapshots or {})   # ticker -> snap
        self.grouped: dict = dict(grouped or {})       # "YYYY-MM-DD" -> {ticker: close}
        self.snapshot_error: Exception | None = snapshot_error
        self.calls: list[tuple] = []

    def get_snapshot_all(self, market_type, tickers=None, **kw):
        self.calls.append(("snapshot_all", tuple(tickers or ())))
        if self.snapshot_error:
            raise self.snapshot_error
        return [self.snapshots[t] for t in tickers if t in self.snapshots]

    def get_snapshot_ticker(self, market_type, ticker, **kw):
        self.calls.append(("snapshot_ticker", ticker))
        if self.snapshot_error:
            raise self.snapshot_error
        if ticker not in self.snapshots:
            raise BadResponse(NOT_FOUND)
        return self.snapshots[ticker]

    def get_grouped_daily_aggs(self, date, adjusted=None, **kw):
        self.calls.append(("grouped", date))
        return [NS(ticker=t, close=c) for t, c in self.grouped.get(date, {}).items()]
