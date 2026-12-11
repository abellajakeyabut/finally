import type { Portfolio, Position, PriceUpdate } from '../types'

export interface LivePosition extends Position {
  weight: number // fraction of positions value, 0..1
}

export interface LivePortfolio {
  cash: number
  positions: LivePosition[]
  positionsValue: number
  totalValue: number
  unrealizedPnl: number
}

/**
 * Re-value the positions from /api/portfolio with the latest SSE prices
 * (DECISIONS.md §1 item 13: the frontend computes live totals).
 */
export function computeLivePortfolio(
  portfolio: Portfolio | null,
  prices: Record<string, PriceUpdate>,
): LivePortfolio | null {
  if (!portfolio) return null
  const valued = portfolio.positions.map((pos) => {
    const live = prices[pos.ticker]?.price
    const current = live ?? pos.current_price ?? pos.avg_cost
    const marketValue = pos.quantity * current
    const cost = pos.quantity * pos.avg_cost
    const pnl = marketValue - cost
    return {
      ...pos,
      current_price: current,
      market_value: marketValue,
      unrealized_pnl: pnl,
      unrealized_pnl_percent: pos.avg_cost > 0 ? ((current - pos.avg_cost) / pos.avg_cost) * 100 : 0,
      weight: 0,
    }
  })
  const positionsValue = valued.reduce((s, p) => s + p.market_value, 0)
  for (const p of valued) p.weight = positionsValue > 0 ? p.market_value / positionsValue : 0
  valued.sort((a, b) => b.market_value - a.market_value)
  return {
    cash: portfolio.cash_balance,
    positions: valued,
    positionsValue,
    totalValue: portfolio.cash_balance + positionsValue,
    unrealizedPnl: valued.reduce((s, p) => s + p.unrealized_pnl, 0),
  }
}
