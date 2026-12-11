import { test, expect } from '@playwright/test';
import { DEFAULT_TICKERS, getPortfolio, moneyOf, openApp } from './helpers';

test.describe('Fresh start', () => {
  test('shows the 10 default tickers in the watchlist', async ({ page }) => {
    await openApp(page);
    for (const t of DEFAULT_TICKERS) {
      await expect(page.getByTestId(`watchlist-row-${t}`)).toBeVisible();
      await expect(page.getByTestId(`price-${t}`)).toBeVisible();
    }
  });

  test('shows the cash balance from the backend ($10,000.00 on a fresh database)', async ({ page, request }) => {
    const pf = await getPortfolio(request);
    await openApp(page);
    const cash = page.getByTestId('cash-balance');
    await expect(cash).toBeVisible();
    await expect.poll(() => moneyOf(cash)).toBeCloseTo(pf.cash_balance, 2);

    // On an untouched database (the compose run starts with an empty tmpfs) the
    // seeded balance must be exactly $10,000.00.
    if (pf.positions.length === 0 && pf.cash_balance === 10000) {
      await expect(cash).toContainText('10,000.00');
    }
    await expect(page.getByTestId('total-value')).toBeVisible();
  });

  test('prices are streaming (price text changes)', async ({ page }) => {
    await openApp(page);
    // Watch several tickers: any one changing proves the stream is live.
    const watched = ['AAPL', 'MSFT', 'NVDA', 'TSLA'];
    const initial = await Promise.all(watched.map((t) => page.getByTestId(`price-${t}`).textContent()));
    await expect
      .poll(
        async () => {
          const now = await Promise.all(watched.map((t) => page.getByTestId(`price-${t}`).textContent()));
          return now.some((txt, i) => txt !== initial[i] && /\d/.test(txt ?? ''));
        },
        { timeout: 15_000 },
      )
      .toBe(true);
  });
});
