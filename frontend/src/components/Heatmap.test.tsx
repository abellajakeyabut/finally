import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { Heatmap, heatColor, pnlClass } from './Heatmap'
import type { LivePosition } from '../lib/portfolio'

const pos = (ticker: string, mv: number, pct: number): LivePosition => ({
  ticker,
  quantity: 1,
  avg_cost: mv,
  current_price: mv,
  market_value: mv,
  unrealized_pnl: (mv * pct) / 100,
  unrealized_pnl_percent: pct,
  weight: 0,
})

describe('Heatmap', () => {
  it('shows the empty state with no positions', () => {
    render(<Heatmap positions={[]} />)
    expect(screen.getByTestId('heatmap')).toHaveTextContent('No positions yet')
  })

  it('renders a cell per position with the P&L class', () => {
    render(<Heatmap positions={[pos('AAPL', 2000, 3.2), pos('TSLA', 800, -1.5), pos('MSFT', 500, 0)]} />)
    expect(screen.getByTestId('heatmap-cell-AAPL')).toHaveClass('pnl-positive')
    expect(screen.getByTestId('heatmap-cell-TSLA')).toHaveClass('pnl-negative')
    expect(screen.getByTestId('heatmap-cell-MSFT')).toHaveClass('pnl-positive')
  })

  it('sizes cells by weight', () => {
    render(<Heatmap positions={[pos('AAPL', 3000, 1), pos('TSLA', 1000, 1)]} />)
    const area = (t: string) => {
      const r = screen.getByTestId(`heatmap-cell-${t}`).querySelector('rect')!
      return Number(r.getAttribute('width')) * Number(r.getAttribute('height'))
    }
    expect(area('AAPL') / area('TSLA')).toBeCloseTo(3, 0)
  })

  it('maps P&L to colour and class', () => {
    expect(heatColor(2)).toMatch(/^rgba\(46, 160, 67/)
    expect(heatColor(-2)).toMatch(/^rgba\(218, 54, 51/)
    expect(pnlClass(-0.01)).toBe('pnl-negative')
    expect(pnlClass(0.01)).toBe('pnl-positive')
  })
})
