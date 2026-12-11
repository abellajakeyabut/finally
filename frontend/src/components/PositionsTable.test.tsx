import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { PositionsTable } from './PositionsTable'

describe('PositionsTable', () => {
  it('shows the empty state', () => {
    render(<PositionsTable positions={[]} />)
    expect(screen.getByText('No positions yet')).toBeInTheDocument()
  })

  it('renders position rows with P&L', () => {
    render(
      <PositionsTable
        positions={[
          { ticker: 'AAPL', quantity: 10, avg_cost: 100, current_price: 110, market_value: 1100, unrealized_pnl: 100, unrealized_pnl_percent: 10, weight: 1 },
        ]}
      />,
    )
    const row = screen.getByTestId('position-row-AAPL')
    expect(row).toHaveTextContent('AAPL')
    expect(row).toHaveTextContent('$1,100.00')
    expect(row).toHaveTextContent('+$100.00')
    expect(row).toHaveTextContent('+10.00%')
    expect(screen.getByTestId('position-qty-AAPL')).toHaveTextContent('10')
  })
})
