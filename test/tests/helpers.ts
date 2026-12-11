import { APIRequestContext, Locator, Page, expect } from '@playwright/test';

export const DEFAULT_TICKERS = ['AAPL', 'GOOGL', 'MSFT', 'AMZN', 'TSLA', 'NVDA', 'META', 'JPM', 'V', 'NFLX'];

export interface Position {
  ticker: string;
  quantity: number;
  avg_cost: number;
  current_price: number;
  unrealized_pnl: number;
  unrealized_pnl_percent: number;
}

export interface Portfolio {
  cash_balance: number;
  positions: Position[];
  total_value: number;
}

/** Parse a formatted money string such as "$10,000.00" or "-$1,234.5" into a number. */
export function parseMoney(text: string | null): number {
  if (!text) return NaN;
  const negative = /-|\(/.test(text);
  const cleaned = text.replace(/[^0-9.]/g, '');
  const value = parseFloat(cleaned);
  return negative ? -value : value;
}

export async function moneyOf(locator: Locator): Promise<number> {
  return parseMoney(await locator.textContent());
}

export async function getPortfolio(request: APIRequestContext): Promise<Portfolio> {
  const res = await request.get('/api/portfolio');
  expect(res.status()).toBe(200);
  return res.json();
}

export async function getWatchlist(request: APIRequestContext): Promise<string[]> {
  const res = await request.get('/api/watchlist');
  expect(res.status()).toBe(200);
  const body: { ticker: string }[] = await res.json();
  return body.map((e) => e.ticker);
}

export async function ensureNotWatched(request: APIRequestContext, ticker: string): Promise<void> {
  const res = await request.delete(`/api/watchlist/${ticker}`);
  expect([204, 404]).toContain(res.status());
}

export async function ensureWatched(request: APIRequestContext, ticker: string): Promise<void> {
  const res = await request.post('/api/watchlist', { data: { ticker } });
  if (res.status() !== 201) {
    expect(res.status()).toBe(400);
    expect((await res.json()).detail).toBe('Already in watchlist');
  }
}

export async function apiTrade(
  request: APIRequestContext,
  ticker: string,
  side: 'buy' | 'sell',
  quantity: number,
): Promise<void> {
  const res = await request.post('/api/portfolio/trade', { data: { ticker, side, quantity } });
  expect(res.status(), await res.text()).toBe(200);
}

/** Sell any held quantity of a ticker through the API so a test starts flat. */
export async function flatten(request: APIRequestContext, ticker: string): Promise<void> {
  const pf = await getPortfolio(request);
  const pos = pf.positions.find((p) => p.ticker === ticker);
  if (pos && pos.quantity > 0) await apiTrade(request, ticker, 'sell', pos.quantity);
}

/** Wait until a ticker has a cached price, so trades on it will fill. */
export async function waitForPrice(request: APIRequestContext, ticker: string): Promise<void> {
  await expect
    .poll(async () => {
      const res = await request.get('/api/watchlist');
      const body: { ticker: string; price: number | null }[] = await res.json();
      return body.find((e) => e.ticker === ticker)?.price ?? null;
    })
    .not.toBeNull();
}

/** Open the app and wait for the SSE connection to be live. */
export async function openApp(page: Page): Promise<void> {
  await page.goto('/');
  await expect(page.getByTestId('connection-status')).toHaveAttribute('data-status', 'connected', { timeout: 15_000 });
}
