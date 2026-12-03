import { describe, expect, it } from "vitest";
import { parseWatchlist } from "./api";
import { formatPercent, formatSignedUsd, formatUsd, signClass } from "./format";
import { computeLivePortfolio } from "./portfolio";
import { squarify } from "./treemap";
import type { Quote } from "./types";
import { applyBatch, HISTORY_LIMIT } from "./usePriceStream";

const quote = (ticker: string, price: number, timestamp: number, open = 100): Quote => ({
  ticker,
  price,
  previous_price: price,
  open_price: open,
  change: price - open,
  change_percent: ((price - open) / open) * 100,
  direction: "flat",
  timestamp,
});

describe("format", () => {
  it("formats currency, signs and percentages", () => {
    expect(formatUsd(10000)).toBe("$10,000.00");
    expect(formatUsd(null)).toBe("—");
    expect(formatSignedUsd(-12.5)).toBe("-$12.50");
    expect(formatSignedUsd(3)).toBe("+$3.00");
    expect(formatPercent(1.234)).toBe("+1.23%");
    expect(formatPercent(-0.5)).toBe("-0.50%");
    expect(signClass(1)).toBe("text-up");
    expect(signClass(-1)).toBe("text-down");
    expect(signClass(0)).toBe("text-muted");
  });
});

describe("parseWatchlist", () => {
  it("accepts objects, strings and a wrapped list", () => {
    expect(parseWatchlist([{ ticker: "AAPL", price: 1 }, { ticker: "MSFT" }])).toEqual(["AAPL", "MSFT"]);
    expect(parseWatchlist(["TSLA"])).toEqual(["TSLA"]);
    expect(parseWatchlist({ watchlist: [{ ticker: "V" }] })).toEqual(["V"]);
    expect(parseWatchlist(null)).toEqual([]);
  });
});

describe("computeLivePortfolio", () => {
  it("values positions at streamed prices and computes P&L and weights", () => {
    const live = computeLivePortfolio(
      {
        cash_balance: 5000,
        positions: [
          { ticker: "AAPL", quantity: 10, avg_cost: 100, current_price: 105 },
          { ticker: "TSLA", quantity: 5, avg_cost: 200 },
        ],
      },
      { AAPL: quote("AAPL", 110, 1) },
    );
    // AAPL uses the streamed 110; TSLA has no quote and no current_price -> avg cost.
    expect(live.positions.map((p) => p.ticker)).toEqual(["AAPL", "TSLA"]);
    const aapl = live.positions[0];
    expect(aapl.marketValue).toBe(1100);
    expect(aapl.pnl).toBe(100);
    expect(aapl.pnlPercent).toBeCloseTo(10);
    expect(live.invested).toBe(2100);
    expect(live.totalValue).toBe(7100);
    expect(live.pnl).toBe(100);
    expect(aapl.weight + live.positions[1].weight).toBeCloseTo(1);
  });

  it("falls back to the REST price, and drops zero-quantity rows", () => {
    const live = computeLivePortfolio(
      {
        cash_balance: 0,
        positions: [
          { ticker: "MSFT", quantity: 2, avg_cost: 400, current_price: 380 },
          { ticker: "NFLX", quantity: 0, avg_cost: 500 },
        ],
      },
      {},
    );
    expect(live.positions).toHaveLength(1);
    expect(live.positions[0].pnl).toBe(-40);
    expect(live.positions[0].pnlPercent).toBeCloseTo(-5);
  });
});

describe("squarify", () => {
  it("tiles the whole box with one rect per positive item", () => {
    const rects = squarify(
      [6, 6, 4, 3, 2, 2, 1].map((v, i) => ({ value: v, data: i })),
      600,
      400,
    );
    expect(rects).toHaveLength(7);
    const area = rects.reduce((s, r) => s + r.w * r.h, 0);
    expect(area).toBeCloseTo(600 * 400);
    for (const r of rects) {
      expect(r.x).toBeGreaterThanOrEqual(-1e-9);
      expect(r.y).toBeGreaterThanOrEqual(-1e-9);
      expect(r.x + r.w).toBeLessThanOrEqual(600 + 1e-6);
      expect(r.y + r.h).toBeLessThanOrEqual(400 + 1e-6);
    }
  });

  it("sizes rects in proportion to value and skips non-positive values", () => {
    const rects = squarify(
      [
        { value: 3, data: "a" },
        { value: 1, data: "b" },
        { value: 0, data: "c" },
      ],
      100,
      100,
    );
    expect(rects.map((r) => r.data).sort()).toEqual(["a", "b"]);
    const a = rects.find((r) => r.data === "a")!;
    expect(a.w * a.h).toBeCloseTo(7500);
  });

  it("returns nothing for empty input", () => {
    expect(squarify([], 100, 100)).toEqual([]);
  });
});

describe("applyBatch", () => {
  it("records each new tick in quotes and history", () => {
    let s = { quotes: {}, history: {} };
    s = applyBatch(s, [quote("AAPL", 100, 1), quote("MSFT", 50, 1)]);
    s = applyBatch(s, [quote("AAPL", 101, 1.5), quote("MSFT", 51, 1.5)]);
    expect(s.quotes).toHaveProperty("AAPL.price", 101);
    expect((s.history as Record<string, unknown[]>).AAPL).toHaveLength(2);
    expect((s.history as Record<string, unknown[]>).MSFT).toHaveLength(2);
  });

  it("returns the same object when nothing changed (no re-render)", () => {
    const s = applyBatch({ quotes: {}, history: {} }, [quote("AAPL", 100, 1)]);
    expect(applyBatch(s, [quote("AAPL", 100, 1)])).toBe(s);
  });

  it("caps history length", () => {
    let s = { quotes: {}, history: {} } as ReturnType<typeof applyBatch>;
    for (let i = 0; i < HISTORY_LIMIT + 50; i++) s = applyBatch(s, [quote("X", 100 + (i % 7), i)]);
    expect(s.history.X).toHaveLength(HISTORY_LIMIT);
    expect(s.history.X[s.history.X.length - 1].time).toBe(HISTORY_LIMIT + 49);
  });
});
