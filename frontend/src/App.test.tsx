import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { jsonResponse, MockEventSource, update } from './test/mocks'
import type { Portfolio } from './types'

let portfolio: Portfolio

function installFetch() {
  portfolio = { cash_balance: 10000, positions: [], positions_value: 0, total_value: 10000, unrealized_pnl: 0 }
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = init?.method ?? 'GET'
    if (url === '/api/portfolio') return jsonResponse(portfolio)
    if (url === '/api/portfolio/history') return jsonResponse([{ total_value: 10000, recorded_at: new Date().toISOString() }])
    if (url === '/api/watchlist' && method === 'GET')
      return jsonResponse([
        { ticker: 'AAPL', price: 190, previous_price: 190, open_price: 190, change_percent: 0, direction: 'flat' },
        { ticker: 'MSFT', price: 400, previous_price: 400, open_price: 400, change_percent: 0, direction: 'flat' },
      ])
    if (url === '/api/watchlist' && method === 'POST')
      return jsonResponse({ ticker: 'PYPL', price: 60, previous_price: 60, open_price: 60, change_percent: 0, direction: 'flat' }, 201)
    if (url.startsWith('/api/watchlist/') && method === 'DELETE') return jsonResponse(null, 204)
    if (url === '/api/portfolio/trade') {
      const body = JSON.parse(String(init?.body))
      portfolio = {
        cash_balance: 10000 - body.quantity * 190,
        positions: [
          { ticker: 'AAPL', quantity: body.quantity, avg_cost: 190, current_price: 190, market_value: 190 * body.quantity, unrealized_pnl: 0, unrealized_pnl_percent: 0 },
        ],
        positions_value: 190 * body.quantity,
        total_value: 10000,
        unrealized_pnl: 0,
      }
      return jsonResponse({
        trade: { id: 't1', ticker: 'AAPL', side: 'buy', quantity: body.quantity, price: 190, executed_at: '' },
        cash_balance: portfolio.cash_balance,
      })
    }
    if (url === '/api/chat/history') return jsonResponse([])
    return jsonResponse({ detail: 'Not found' }, 404)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

describe('App', () => {
  beforeEach(() => {
    MockEventSource.install()
    installFetch()
  })

  it('renders the default state and streams prices', async () => {
    render(<App />)
    expect(await screen.findByTestId('watchlist-row-AAPL')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByTestId('cash-balance')).toHaveTextContent('$10,000.00'))
    expect(screen.getByTestId('total-value')).toHaveTextContent('$10,000.00')
    expect(screen.getAllByText('No positions yet')).toHaveLength(2)

    act(() => {
      MockEventSource.latest().open()
      MockEventSource.latest().emit([update('AAPL', 192.5)])
    })
    expect(screen.getByTestId('connection-status')).toHaveAttribute('data-status', 'connected')
    expect(screen.getByTestId('price-AAPL')).toHaveTextContent('192.50')
  })

  it('buys shares and shows the position, live-valued from SSE', async () => {
    const user = userEvent.setup()
    render(<App />)
    await screen.findByTestId('watchlist-row-AAPL')
    await user.type(screen.getByTestId('trade-ticker'), 'AAPL')
    await user.type(screen.getByTestId('trade-quantity'), '10')
    await user.click(screen.getByTestId('trade-buy'))

    expect(await screen.findByTestId('position-row-AAPL')).toBeInTheDocument()
    expect(screen.getByTestId('cash-balance')).toHaveTextContent('$8,100.00')
    expect(screen.getByTestId('heatmap-cell-AAPL')).toHaveClass('pnl-positive')

    act(() => MockEventSource.latest().emit([update('AAPL', 180)]))
    expect(screen.getByTestId('total-value')).toHaveTextContent('$9,900.00')
    expect(screen.getByTestId('heatmap-cell-AAPL')).toHaveClass('pnl-negative')
  })

  it('adds and removes watchlist tickers', async () => {
    const user = userEvent.setup()
    render(<App />)
    await screen.findByTestId('watchlist-row-AAPL')
    await user.type(screen.getByTestId('watchlist-add-input'), 'PYPL')
    await user.click(screen.getByTestId('watchlist-add-button'))
    expect(await screen.findByTestId('watchlist-row-PYPL')).toBeInTheDocument()

    await user.click(screen.getByTestId('watchlist-remove-MSFT'))
    await waitFor(() => expect(screen.queryByTestId('watchlist-row-MSFT')).not.toBeInTheDocument())
  })
})
