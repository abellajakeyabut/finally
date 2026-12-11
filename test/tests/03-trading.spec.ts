import { test, expect, Page } from '@playwright/test';
import { apiTrade, flatten, getPortfolio, moneyOf, openApp, waitForPrice } from './helpers';

async function trade(page: Page, ticker: string, quantity: number | string, side: 'buy' | 'sell') {
  await page.getByTestId('trade-ticker').fill(ticker);
  await page.getByTestId('trade-quantity').fill(String(quantity));
  await page.getByTestId(side === 'buy' ? 'trade-buy' : 'trade-sell').click();
}

test.describe('Trading', () => {
  test('buy shares: cash decreases and a position row appears', async ({ page, request }) => {
    const ticker = 'GOOGL';
    await flatten(request, ticker);
    await waitForPrice(request, ticker);
    await openApp(page);

    const cash = page.getByTestId('cash-balance');
    await expect(page.getByTestId(`position-row-${ticker}`)).toHaveCount(0);
    const before = await moneyOf(cash);

    await trade(page, ticker, 2, 'buy');

    await expect(page.getByTestId(`position-row-${ticker}`)).toBeVisible();
    await expect(page.getByTestId(`position-row-${ticker}`)).toContainText(ticker);
    await expect.poll(() => moneyOf(cash)).toBeLessThan(before);

    const pf = await getPortfolio(request);
    expect(pf.positions.find((p) => p.ticker === ticker)?.quantity).toBeCloseTo(2, 4);
    await expect.poll(() => moneyOf(cash)).toBeCloseTo(pf.cash_balance, 2);
  });

  test('sell part of a position: cash increases and the row updates', async ({ page, request }) => {
    const ticker = 'AMZN';
    await flatten(request, ticker);
    await waitForPrice(request, ticker);
    await apiTrade(request, ticker, 'buy', 3);
    await openApp(page);

    const row = page.getByTestId(`position-row-${ticker}`);
    await expect(row).toBeVisible();
    const cash = page.getByTestId('cash-balance');
    await expect.poll(async () => moneyOf(cash)).toBeCloseTo((await getPortfolio(request)).cash_balance, 2);
    const before = await moneyOf(cash);

    await trade(page, ticker, 1, 'sell');

    await expect.poll(() => moneyOf(cash)).toBeGreaterThan(before);
    await expect(row).toBeVisible();
    const pf = await getPortfolio(request);
    expect(pf.positions.find((p) => p.ticker === ticker)?.quantity).toBeCloseTo(2, 4);
  });

  test('sell the whole position: the row disappears', async ({ page, request }) => {
    const ticker = 'META';
    await flatten(request, ticker);
    await waitForPrice(request, ticker);
    await apiTrade(request, ticker, 'buy', 2);
    await openApp(page);

    const row = page.getByTestId(`position-row-${ticker}`);
    await expect(row).toBeVisible();
    const cash = page.getByTestId('cash-balance');
    await expect.poll(async () => moneyOf(cash)).toBeCloseTo((await getPortfolio(request)).cash_balance, 2);
    const before = await moneyOf(cash);

    await trade(page, ticker, 2, 'sell');

    await expect(row).toHaveCount(0);
    await expect.poll(() => moneyOf(cash)).toBeGreaterThan(before);
    const pf = await getPortfolio(request);
    expect(pf.positions.find((p) => p.ticker === ticker)).toBeUndefined();
  });

  test('buying with insufficient cash shows an error and changes nothing', async ({ page, request }) => {
    const ticker = 'NFLX';
    await waitForPrice(request, ticker);
    await openApp(page);
    const before = await getPortfolio(request);

    await trade(page, ticker, 10_000_000, 'buy');

    await expect(page.getByTestId('trade-error')).toBeVisible();
    await expect(page.getByTestId('trade-error')).toContainText(/insufficient cash/i);
    const after = await getPortfolio(request);
    expect(after.cash_balance).toBeCloseTo(before.cash_balance, 6);
  });

  test('selling more than held shows an error', async ({ page, request }) => {
    const ticker = 'JPM';
    await flatten(request, ticker);
    await waitForPrice(request, ticker);
    await openApp(page);

    await trade(page, ticker, 5, 'sell');

    await expect(page.getByTestId('trade-error')).toBeVisible();
    await expect(page.getByTestId('trade-error')).toContainText(/insufficient shares/i);
    await expect(page.getByTestId(`position-row-${ticker}`)).toHaveCount(0);
  });
});
