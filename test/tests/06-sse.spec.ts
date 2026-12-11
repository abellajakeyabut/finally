import { test, expect } from '@playwright/test';
import { openApp } from './helpers';

test.describe('SSE connection', () => {
  test('connection status is "connected" on load and again after a reload', async ({ page }) => {
    await openApp(page);
    const status = page.getByTestId('connection-status');
    await expect(status).toHaveAttribute('data-status', 'connected');

    await page.reload();
    await expect(status).toHaveAttribute('data-status', 'connected', { timeout: 15_000 });

    // Prices keep updating after the reconnect.
    const watched = ['AAPL', 'MSFT', 'NVDA', 'TSLA'];
    const read = () => Promise.all(watched.map((t) => page.getByTestId(`price-${t}`).textContent()));
    const before = await read();
    await expect
      .poll(async () => (await read()).some((txt, i) => txt !== before[i]), { timeout: 15_000 })
      .toBe(true);
  });

  test('the SSE endpoint streams batched JSON price events', async ({ page }) => {
    await page.goto('/');
    const events = await page.evaluate(
      () =>
        new Promise<unknown[]>((resolve, reject) => {
          const es = new EventSource('/api/stream/prices');
          const got: unknown[] = [];
          const timer = setTimeout(() => {
            es.close();
            reject(new Error('no SSE events within 10s'));
          }, 10_000);
          es.onmessage = (e) => {
            got.push(JSON.parse(e.data));
            if (got.length >= 2) {
              clearTimeout(timer);
              es.close();
              resolve(got);
            }
          };
        }),
    );
    const first = events[0] as Record<string, unknown>[];
    expect(Array.isArray(first)).toBe(true);
    expect(first.length).toBeGreaterThan(0);
    for (const key of ['ticker', 'price', 'previous_price', 'timestamp', 'direction']) {
      expect(first[0]).toHaveProperty(key);
    }
  });
});
