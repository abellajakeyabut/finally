import { test, expect } from '@playwright/test';
import { apiTrade, getPortfolio, openApp, waitForPrice } from './helpers';

test.describe('Portfolio visualisation', () => {
  test('heatmap has a cell per position with a P&L class', async ({ page, request }) => {
    for (const t of ['NVDA', 'TSLA']) {
      await waitForPrice(request, t);
      await apiTrade(request, t, 'buy', 1);
    }
    await openApp(page);

    await expect(page.getByTestId('heatmap')).toBeVisible();
    const pf = await getPortfolio(request);
    expect(pf.positions.length).toBeGreaterThan(0);
    for (const p of pf.positions) {
      const cell = page.getByTestId(`heatmap-cell-${p.ticker}`);
      await expect(cell).toBeVisible();
      await expect(cell).toHaveClass(/\bpnl-(positive|negative)\b/);
      const cls = (await cell.getAttribute('class')) ?? '';
      // Never both at once.
      expect(cls.includes('pnl-positive') && cls.includes('pnl-negative')).toBe(false);
    }
  });

  test('heatmap colour class follows the sign of unrealised P&L', async ({ page, request }) => {
    await waitForPrice(request, 'NVDA');
    await apiTrade(request, 'NVDA', 'buy', 1);
    await openApp(page);

    // Prices move, so compare UI and API until they agree on a clearly signed
    // position (|P&L%| > 0.05) rather than asserting a single racy snapshot.
    await expect
      .poll(
        async () => {
          const pf = await getPortfolio(request);
          const clear = pf.positions.filter((p) => Math.abs(p.unrealized_pnl_percent) > 0.05);
          if (clear.length === 0) return 'no-clear-position';
          for (const p of clear) {
            const cls = (await page.getByTestId(`heatmap-cell-${p.ticker}`).getAttribute('class')) ?? '';
            const expected = p.unrealized_pnl > 0 ? 'pnl-positive' : 'pnl-negative';
            if (cls.includes(expected)) return 'match';
          }
          return 'mismatch';
        },
        { timeout: 30_000, intervals: [1000] },
      )
      .toBe('match');
  });

  test('P&L chart is present and history has data points', async ({ page, request }) => {
    const res = await request.get('/api/portfolio/history');
    expect(res.status()).toBe(200);
    const history: { total_value: number; recorded_at: string }[] = await res.json();
    expect(history.length).toBeGreaterThanOrEqual(1);

    await openApp(page);
    await expect(page.getByTestId('pnl-chart')).toBeVisible();
  });

  test('positions table shows a row per position', async ({ page, request }) => {
    await waitForPrice(request, 'NVDA');
    await apiTrade(request, 'NVDA', 'buy', 1);
    await openApp(page);
    const pf = await getPortfolio(request);
    for (const p of pf.positions) {
      await expect(page.getByTestId(`position-row-${p.ticker}`)).toBeVisible();
    }
  });
});
