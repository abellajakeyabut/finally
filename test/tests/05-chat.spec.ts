import { test, expect } from '@playwright/test';
import { ensureNotWatched, getPortfolio, getWatchlist, moneyOf, openApp, waitForPrice } from './helpers';

// These tests rely on LLM_MOCK=true (DECISIONS.md section 6).

async function send(page: import('@playwright/test').Page, text: string) {
  await page.getByTestId('chat-input').fill(text);
  await page.getByTestId('chat-send').click();
}

test.describe('AI chat (mock LLM)', () => {
  test('plain message gets an assistant reply', async ({ page }) => {
    await openApp(page);
    const assistant = page.locator('[data-testid="chat-message"][data-role="assistant"]');
    const before = await assistant.count();

    await send(page, 'hello there');

    await expect(page.locator('[data-testid="chat-message"][data-role="user"]').last()).toContainText('hello there');
    await expect(assistant).toHaveCount(before + 1);
    await expect(assistant.last()).toContainText("Mock: I'm FinAlly, your AI trading assistant");
    await expect(page.getByTestId('chat-loading')).toHaveCount(0);
  });

  test('"buy" executes a trade shown inline and the position appears', async ({ page, request }) => {
    await waitForPrice(request, 'AAPL');
    const pfBefore = await getPortfolio(request);
    const heldBefore = pfBefore.positions.find((p) => p.ticker === 'AAPL')?.quantity ?? 0;
    await openApp(page);
    const assistant = page.locator('[data-testid="chat-message"][data-role="assistant"]');
    const actionsBefore = await page.getByTestId('chat-action').count();
    const cash = page.getByTestId('cash-balance');
    await expect.poll(() => moneyOf(cash)).toBeCloseTo(pfBefore.cash_balance, 2);

    await send(page, 'Please buy some Apple');

    await expect(assistant.last()).toContainText('Mock: buying 1 AAPL.');
    await expect(page.getByTestId('chat-action')).toHaveCount(actionsBefore + 1);
    await expect(page.getByTestId('chat-action').last()).toContainText('AAPL');
    await expect(page.getByTestId('position-row-AAPL')).toBeVisible();
    await expect.poll(() => moneyOf(cash)).toBeLessThan(pfBefore.cash_balance);

    const pfAfter = await getPortfolio(request);
    expect(pfAfter.positions.find((p) => p.ticker === 'AAPL')?.quantity).toBeCloseTo(heldBefore + 1, 4);
  });

  test('"watch" adds PYPL to the watchlist', async ({ page, request }) => {
    await ensureNotWatched(request, 'PYPL');
    await openApp(page);
    await expect(page.getByTestId('watchlist-row-PYPL')).toHaveCount(0);
    const actionsBefore = await page.getByTestId('chat-action').count();

    await send(page, 'watch PayPal for me');

    await expect(page.locator('[data-testid="chat-message"][data-role="assistant"]').last()).toContainText(
      'Mock: adding PYPL to your watchlist.',
    );
    await expect(page.getByTestId('chat-action')).toHaveCount(actionsBefore + 1);
    await expect(page.getByTestId('chat-action').last()).toContainText('PYPL');
    await expect(page.getByTestId('watchlist-row-PYPL')).toBeVisible();
    expect(await getWatchlist(request)).toContain('PYPL');

    await ensureNotWatched(request, 'PYPL');
  });

  test('chat history is restored after a reload', async ({ page }) => {
    await openApp(page);
    await send(page, 'remember this hello');
    await expect(page.locator('[data-testid="chat-message"][data-role="assistant"]').last()).toContainText('Mock:');

    await page.reload();
    await expect(page.locator('[data-testid="chat-message"][data-role="user"]').last()).toContainText(
      'remember this hello',
    );
  });
});
