import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { TradeBar } from './TradeBar'
import { ApiError } from '../lib/api'

function Harness({ onTrade }: { onTrade: React.ComponentProps<typeof TradeBar>['onTrade'] }) {
  const [t, setT] = useState('')
  return <TradeBar ticker={t} onTickerChange={setT} cash={10000} onTrade={onTrade} />
}

const ok = (side: 'buy' | 'sell') => ({
  trade: { id: '1', ticker: 'AAPL', side, quantity: 2, price: 190, executed_at: '' },
  cash_balance: 9620,
})

describe('TradeBar', () => {
  it('submits buys and sells with upper-cased tickers', async () => {
    const user = userEvent.setup()
    const onTrade = vi.fn().mockImplementation((_t, _q, side) => Promise.resolve(ok(side)))
    render(<Harness onTrade={onTrade} />)
    await user.type(screen.getByTestId('trade-ticker'), 'aapl')
    await user.type(screen.getByTestId('trade-quantity'), '2')
    await user.click(screen.getByTestId('trade-buy'))
    expect(onTrade).toHaveBeenCalledWith('AAPL', 2, 'buy')
    expect(await screen.findByTestId('trade-success')).toHaveTextContent('Bought 2 AAPL @ 190.00')
    await user.click(screen.getByTestId('trade-sell'))
    expect(onTrade).toHaveBeenLastCalledWith('AAPL', 2, 'sell')
  })

  it('validates quantity locally', async () => {
    const user = userEvent.setup()
    const onTrade = vi.fn()
    render(<Harness onTrade={onTrade} />)
    await user.type(screen.getByTestId('trade-ticker'), 'AAPL')
    await user.click(screen.getByTestId('trade-buy'))
    expect(screen.getByTestId('trade-error')).toHaveTextContent('Quantity must be greater than 0')
    expect(onTrade).not.toHaveBeenCalled()
  })

  it('shows the backend error detail', async () => {
    const user = userEvent.setup()
    const onTrade = vi.fn().mockRejectedValue(new ApiError(400, 'Insufficient cash: need $19000.00, have $10000.00'))
    render(<Harness onTrade={onTrade} />)
    await user.type(screen.getByTestId('trade-ticker'), 'AAPL')
    await user.type(screen.getByTestId('trade-quantity'), '100')
    await user.click(screen.getByTestId('trade-buy'))
    expect(await screen.findByTestId('trade-error')).toHaveTextContent('Insufficient cash')
  })
})
