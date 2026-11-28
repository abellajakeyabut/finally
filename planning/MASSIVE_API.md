# Massive API Reference (formerly Polygon.io)

Reference for the Market Data agent. Covers the endpoints FinAlly needs to get current and end-of-day prices for several tickers at once, with REST and Python examples.

Researched 2026-11-29 against the Massive REST docs and the `massive-com/client-python` source. Re-check anything marked "verify" before relying on it.

## 1. Basics

| Item | Value |
|---|---|
| Rebrand | Polygon.io became Massive.com on 2025-10-30. Existing keys keep working. |
| Base URL | `https://api.massive.com` (`https://api.polygon.io` is still accepted for now) |
| Auth | `Authorization: Bearer <MASSIVE_API_KEY>` header. The Python client sends it this way. The legacy `?apiKey=<key>` query parameter is also accepted by the REST API (verify). |
| Python package | `uv add massive` (Python 3.10+), `from massive import RESTClient` |
| Env var | `MASSIVE_API_KEY`. The client reads it as the default for `api_key`. |

## 2. Plans, data freshness, rate limits

Stocks plans, per the endpoint docs:

| Plan | Snapshots | Grouped daily / previous close | Freshness | Rate limit |
|---|---|---|---|---|
| Basic (free) | Not included | Included | End of day | 5 requests/minute |
| Starter | Included | Included | 15-minute delayed | Unlimited |
| Developer | Included | Included | 15-minute delayed | Unlimited |
| Advanced | Included | Included | Real-time | Unlimited |
| Business | Included, plus `fmv` | Included | Real-time | Unlimited |

Key consequences for FinAlly:

- **A free key cannot call the snapshot endpoints.** It gets end-of-day data only, through grouped daily bars or previous close.
- Rate limits apply per asset class. Extra API keys do not raise them.
- Only Advanced and Business are truly real-time. Starter and Developer lag by 15 minutes.

Error responses:

| Status | Meaning | Body |
|---|---|---|
| 429 | Rate limit exceeded | `{"status": "ERROR", "error": "...exceeded the maximum requests per minute..."}` |
| 403 | `NOT_AUTHORIZED`: the endpoint, or data this recent, is not in your plan | `{"status": "NOT_AUTHORIZED", "message": "..."}` |
| 401 | Missing or invalid key | |

The Python client retries 413, 429, 499 and 5xx automatically (3 retries, backoff factor 0.1). Any other non-200 response raises `massive.exceptions.BadResponse`.

## 3. Endpoint: Full Market Snapshot (current prices, many tickers, one call)

The main endpoint for live polling. One request returns the current state of every ticker in the list.

```
GET /v2/snapshot/locale/us/markets/stocks/tickers?tickers=AAPL,MSFT,NVDA
```

| Param | Type | Notes |
|---|---|---|
| `tickers` | comma-separated string | Case-sensitive. Omit it to get the whole market (about 10k tickers). |
| `include_otc` | bool | Default `false` |

Response (illustrative values; field names are from the docs):

```json
{
  "status": "OK",
  "count": 1,
  "tickers": [
    {
      "ticker": "AAPL",
      "todaysChange": 1.52,
      "todaysChangePerc": 0.79,
      "updated": 1764424800000000000,
      "day":     {"o": 191.2, "h": 193.9, "l": 190.8, "c": 193.1, "v": 41234567, "vw": 192.4},
      "prevDay": {"o": 189.9, "h": 192.0, "l": 189.1, "c": 191.58, "v": 52345678, "vw": 190.9},
      "min":     {"o": 193.0, "h": 193.2, "l": 192.9, "c": 193.1, "v": 120345, "vw": 193.05,
                  "av": 41234567, "n": 812, "t": 1764424740000},
      "lastTrade": {"p": 193.12, "s": 100, "x": 4, "t": 1764424799123456789},
      "lastQuote": {"p": 193.10, "s": 2, "P": 193.13, "S": 3, "t": 1764424799223456789}
    }
  ]
}
```

Field notes:

- `lastTrade.p` is the last trade price. `lastTrade` and `lastQuote` appear only if your plan includes them.
- `day` is today's bar so far, and `prevDay` is the previous session's bar. `prevDay.c` is the correct baseline for "daily change %".
- `updated` and `lastTrade.t` are Unix **nanoseconds**. `min.t` is Unix milliseconds.
- Snapshot data is cleared each night (3:30 AM ET per the REST docs, "12am EST" per the client docstring) and fills in again from about 4:00 AM ET. In the early morning, `day` fields can be `0`, so fall back to `prevDay.c`.

Python:

```python
from massive import RESTClient

client = RESTClient(api_key=api_key)

snapshots = client.get_snapshot_all("stocks", tickers=["AAPL", "MSFT", "NVDA"])
for s in snapshots:
    price = (s.last_trade.price if s.last_trade else None) or s.min.close or s.day.close or s.prev_day.close
    print(s.ticker, price, s.prev_day.close, s.todays_change_percent, s.updated)
```

Signature (from the SDK source):

```python
def get_snapshot_all(
    self,
    market_type: Union[str, SnapshotMarketType],   # "stocks"
    tickers: Optional[Union[str, List[str]]] = None,  # a list is joined with commas
    params: Optional[Dict[str, Any]] = None,
    raw: bool = False,
    include_otc: Optional[bool] = False,
    options: Optional[RequestOptionBuilder] = None,
) -> Union[List[TickerSnapshot], HTTPResponse]
```

`TickerSnapshot` attributes:

| JSON | Python | Type |
|---|---|---|
| `ticker` | `ticker` | str |
| `day` | `day` | `Agg` (`open`, `high`, `low`, `close`, `volume`, `vwap`, `timestamp`, `transactions`) |
| `prevDay` | `prev_day` | `Agg` |
| `min` | `min` | `MinuteSnapshot` (`open`, `high`, `low`, `close`, `volume`, `vwap`, `accumulated_volume`, `timestamp`, `transactions`) |
| `lastTrade` | `last_trade` | `LastTrade` (`price`, `size`, `exchange`, `sip_timestamp`, ...) |
| `lastQuote` | `last_quote` | `LastQuote` (`bid_price`, `bid_size`, `ask_price`, `ask_size`, `sip_timestamp`, ...) |
| `todaysChange` | `todays_change` | float |
| `todaysChangePerc` | `todays_change_percent` | float |
| `updated` | `updated` | int (ns) |

A single ticker: `client.get_snapshot_ticker("stocks", "AAPL")` calls `GET /v2/snapshot/locale/us/markets/stocks/tickers/AAPL`. This is useful for checking a new watchlist ticker. An unknown ticker raises `BadResponse` (404) or comes back empty.

## 4. Endpoint: Unified Snapshot (alternative, multi-asset)

```
GET /v3/snapshot?ticker.any_of=AAPL,MSFT,NVDA&limit=250
```

- Accepts up to 250 tickers per call. More than that returns 400; it does not silently truncate.
- Mixes asset classes in one call (`O:` options, `X:` crypto, `C:` forex, `I:` indices).
- Unknown tickers come back in `results` with `error` and `message` fields. That makes validation straightforward.
- Each result holds `ticker`, `type`, `market_status`, `session` (`open`, `high`, `low`, `close`, `change`, `change_percent`, `previous_close`, `volume`), `last_trade` and `last_quote`.
- The same plan access applies as for the full market snapshot: not on Basic.

```python
for s in client.list_universal_snapshots(ticker_any_of=["AAPL", "MSFT"], limit=250):
    if s.error:
        print(s.ticker, "invalid:", s.message)
    else:
        print(s.ticker, s.session.close, s.session.previous_close, s.session.change_percent)
```

FinAlly uses the v2 full market snapshot because its stock-only response is simpler. Use v3 only if multi-asset support is added later.

## 5. Endpoint: Grouped Daily Bars (end of day, whole market, one call)

The free-tier workhorse. One request returns the daily OHLCV bar for **every** US stock on a given date, so filter locally for the tickers you watch.

```
GET /v2/aggs/grouped/locale/us/market/stocks/2026-11-27?adjusted=true
```

```json
{
  "status": "OK",
  "adjusted": true,
  "queryCount": 10432,
  "resultsCount": 10432,
  "results": [
    {"T": "AAPL", "o": 189.9, "h": 192.0, "l": 189.1, "c": 191.58, "v": 52345678, "vw": 190.9, "t": 1764277200000, "n": 612345}
  ]
}
```

- `T` is the ticker, `t` is Unix ms, and `n` is the trade count.
- A weekend or market holiday returns an empty `results` list (`resultsCount: 0`). Step back one day at a time until results appear.
- Available on all plans, with up to 2 years of history on Basic.

```python
from datetime import date, timedelta

def latest_eod_closes(client: RESTClient, tickers: set[str]) -> dict[str, tuple[float, float]]:
    """Return {ticker: (last_close, previous_close)} from the two most recent trading days."""
    days, d = [], date.today() - timedelta(days=1)
    while len(days) < 2:
        bars = client.get_grouped_daily_aggs(d.isoformat(), adjusted=True)
        if bars:
            days.append({b.ticker: b.close for b in bars if b.ticker in tickers})
        d -= timedelta(days=1)
    latest, prior = days
    return {t: (latest[t], prior.get(t, latest[t])) for t in latest}
```

Two trading days usually cost 2 or 3 calls, including skipped weekends, which fits inside the 5/minute budget.

Signature:

```python
def get_grouped_daily_aggs(
    self,
    date: Union[str, date],
    adjusted: Optional[bool] = None,
    params: Optional[Dict[str, Any]] = None,
    raw: bool = False,
    locale: str = "us",
    market_type: str = "stocks",
    include_otc: bool = False,
    options: Optional[RequestOptionBuilder] = None,
) -> Union[List[GroupedDailyAgg], HTTPResponse]
# GroupedDailyAgg: ticker, open, high, low, close, volume, vwap, timestamp, transactions, otc
```

## 6. Endpoint: Previous Close (end of day, one ticker)

```
GET /v2/aggs/ticker/AAPL/prev?adjusted=true
```

```python
bar = client.get_previous_close_agg("AAPL")   # returns a PreviousCloseAgg; some versions return a list, so check
```

This costs one call per ticker, so on the free tier it suits only validating a single new ticker. Use grouped daily for batches.

## 7. Endpoint: Historical bars (optional, for charts)

```
GET /v2/aggs/ticker/AAPL/range/1/day/2026-01-01/2026-11-27
```

```python
bars = list(client.list_aggs("AAPL", 1, "day", "2026-01-01", "2026-11-27", limit=50000))
```

`list_aggs` handles pagination for you. FinAlly does not need it for the MVP, because charts build up from the SSE stream.

## 8. Recommended usage in FinAlly

1. Pass the key explicitly: `RESTClient(api_key=os.environ["MASSIVE_API_KEY"])`. The client's default value is read when the module is imported, which is fragile if `.env` loads later.
2. The client is synchronous (urllib3). Call it from asyncio with `await asyncio.to_thread(...)`.
3. **Mode detection at startup:** call `get_snapshot_all` once.
   - It succeeds: **snapshot mode**. Poll every `MASSIVE_POLL_SECONDS` (default 15) with one call covering all tracked tickers.
   - It raises `BadResponse` with 403 / `NOT_AUTHORIZED` (free plan): **EOD mode**. Load the last two closes from grouped daily bars, then refresh once an hour. Prices stay flat during the session, which is correct for end-of-day data.
4. Price to publish, from a snapshot: `last_trade.price`, else `min.close`, else `day.close`, else `prev_day.close` (the first non-zero value). Baseline for daily change: `prev_day.close`.
5. Ticker validation when adding to the watchlist: in snapshot mode, use `get_snapshot_ticker`. In EOD mode, check that the ticker appears in the latest grouped daily results, which are already cached in memory, so no extra call is needed.
6. On 429 or network errors, log the error, keep the last cached prices and try again on the next interval. Do not crash the poller.

Details of the interface: `MARKET_INTERFACE.md`.

## Sources

- https://massive.com/docs/rest/stocks/snapshots/full-market-snapshot
- https://massive.com/docs/rest/stocks/snapshots/unified-snapshot
- https://massive.com/docs/rest/stocks/aggregates/daily-market-summary
- https://massive.com/docs/rest/stocks/aggregates/previous-day-bar
- https://massive.com/knowledge-base/article/what-is-the-request-limit-for-massives-restful-apis
- https://massive.com/knowledge-base/article/what-is-the-max-number-of-tickers-i-can-pass-through-polygons-snapshot
- https://github.com/massive-com/client-python (`massive/rest/__init__.py`, `snapshot.py`, `aggs.py`, `models/`)
