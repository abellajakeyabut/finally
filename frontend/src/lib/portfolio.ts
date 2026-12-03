import type { Portfolio, Quote } from "./types";

export interface LivePosition {
  ticker: string;
  quantity: number;
  avgCost: number;
  price: number;
  marketValue: number;
  costBasis: number;
  pnl: number;
  pnlPercent: number; // unrealized P&L against avg cost
  weight: number; // share of invested value, 0..1
}

export interface LivePortfolio {
  cash: number;
  positions: LivePosition[];
  invested: number;
  totalValue: number;
  pnl: number;
}

/**
 * Values positions at the latest streamed price (falling back to the price the
 * REST call returned, then to avg cost) so the header and tables stay live
 * without refetching /api/portfolio on every tick.
 */
export function computeLivePortfolio(
  portfolio: Portfolio,
  quotes: Record<string, Quote>,
): LivePortfolio {
  const rows: LivePosition[] = portfolio.positions
    .filter((p) => p.quantity > 0)
    .map((p) => {
      const price = quotes[p.ticker]?.price ?? p.current_price ?? p.avg_cost;
      const marketValue = p.quantity * price;
      const costBasis = p.quantity * p.avg_cost;
      const pnl = marketValue - costBasis;
      return {
        ticker: p.ticker,
        quantity: p.quantity,
        avgCost: p.avg_cost,
        price,
        marketValue,
        costBasis,
        pnl,
        pnlPercent: costBasis > 0 ? (pnl / costBasis) * 100 : 0,
        weight: 0,
      };
    });
  const invested = rows.reduce((sum, r) => sum + r.marketValue, 0);
  for (const r of rows) r.weight = invested > 0 ? r.marketValue / invested : 0;
  rows.sort((a, b) => b.marketValue - a.marketValue);
  return {
    cash: portfolio.cash_balance,
    positions: rows,
    invested,
    totalValue: portfolio.cash_balance + invested,
    pnl: rows.reduce((sum, r) => sum + r.pnl, 0),
  };
}
