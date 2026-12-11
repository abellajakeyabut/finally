import { test, expect } from '@playwright/test';
import { ensureNotWatched, getWatchlist, openApp } from './helpers';

// A ticker outside the defaults and not used by the chat tests (which use PYPL).
const TICKER = 'AMD';

test.describe('Watchlist', () => {
  test.beforeEach(async ({ request }) => {
    await ensureNotWatched(request, TICKER);
  });

  test.afterAll(async ({ request }) => {
    await ensureNotWatched(request, TICKER);
  });

  test('add a ticker, then remove it', async ({ page, request }) => {
    await openApp(page);
    await expect(page.getByTestId(`watchlist-row-${TICKER}`)).toHaveCount(0);

    // Lower case on purpose: the backend normalises tickers to upper case.
    await page.getByTestId('watchlist-add-input').fill(TICKER.toLowerCase());
    await page.getByTestId('watchlist-add-button').click();

    const row = page.getByTestId(`watchlist-row-${TICKER}`);
    await expect(row).toBeVisible();
    expect(await getWatchlist(request)).toContain(TICKER);
    // The new ticker starts streaming a price.
    await expect(page.getByTestId(`price-${TICKER}`)).toContainText(/\d/, { timeout: 15_000 });

    await page.getByTestId(`watchlist-remove-${TICKER}`).click();
    await expect(row).toHaveCount(0);
    expect(await getWatchlist(request)).not.toContain(TICKER);
  });

  test('added ticker survives a reload', async ({ page }) => {
    await openApp(page);
    await page.getByTestId('watchlist-add-input').fill(TICKER);
    await page.getByTestId('watchlist-add-button').click();
    await expect(page.getByTestId(`watchlist-row-${TICKER}`)).toBeVisible();

    await page.reload();
    await expect(page.getByTestId(`watchlist-row-${TICKER}`)).toBeVisible();
  });
});
