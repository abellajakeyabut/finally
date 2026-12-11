import { describe, expect, it } from 'vitest'
import { computeLivePortfolio } from './portfolio'
import type { Portfolio } from '../types'
import { update } from '../test/mocks'

const portfolio: Portfolio = {
  cash_balance: 5000,
  positions: [
    { ticker: 'AAPL', quantity: 10, avg_cost: 100, current_price: 100, market_value: 1000, unrealized_pnl: 0, unrealized_pnl_percent: 0 },
    { ticker: 'TSLA', quantity: 2, avg_cost: 250, current_price: 250, market_value: 500, unrealized_pnl: 0, unrealized_pnl_percent: 0 },
  ],
  positions_value: 1500,
  total_value: 6500,
  unrealized_pnl: 0,
}

describe('computeLivePortfolio', () => {
  it('returns null without a portfolio', () => {
    expect(computeLivePortfolio(null, {})).toBeNull()
  })

  it('uses server prices when there are no live prices', () => {
    const live = computeLivePortfolio(portfolio, {})!
    expect(live.totalValue).toBe(6500)
    expect(live.positionsValue).toBe(1500)
    expect(live.unrealizedPnl).toBe(0)
  })

  it('revalues positions with live SSE prices', () => {
    const live = computeLivePortfolio(portfolio, { AAPL: update('AAPL', 110), TSLA: update('TSLA', 200) })!
    const aapl = live.positions.find((p) => p.ticker === 'AAPL')!
    const tsla = live.positions.find((p) => p.ticker === 'TSLA')!
    expect(aapl.market_value).toBe(1100)
    expect(aapl.unrealized_pnl).toBe(100)
    expect(aapl.unrealized_pnl_percent).toBeCloseTo(10)
    expect(tsla.unrealized_pnl).toBe(-100)
    expect(tsla.unrealized_pnl_percent).toBeCloseTo(-20)
    expect(live.positionsValue).toBe(1500)
    expect(live.totalValue).toBe(6500)
    expect(live.unrealizedPnl).toBe(0)
  })

  it('computes weights that sum to 1 and sorts by market value', () => {
    const live = computeLivePortfolio(portfolio, {})!
    expect(live.positions.map((p) => p.ticker)).toEqual(['AAPL', 'TSLA'])
    expect(live.positions[0].weight).toBeCloseTo(2 / 3)
    expect(live.positions.reduce((s, p) => s + p.weight, 0)).toBeCloseTo(1)
  })

  it('handles an empty portfolio', () => {
    const live = computeLivePortfolio({ ...portfolio, positions: [], cash_balance: 10000 }, {})!
    expect(live.totalValue).toBe(10000)
    expect(live.positions).toEqual([])
  })
})
