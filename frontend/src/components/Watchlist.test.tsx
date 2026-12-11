import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { Watchlist } from './Watchlist'
import type { WatchlistEntry } from '../types'
import { update } from '../test/mocks'

const entries: WatchlistEntry[] = [
  { ticker: 'AAPL', price: 190, previous_price: 189, open_price: 188, change_percent: 1.06, direction: 'up' },
  { ticker: 'MSFT', price: null, previous_price: null, open_price: null, change_percent: null, direction: null },
]

function setup(overrides: Partial<React.ComponentProps<typeof Watchlist>> = {}) {
  const props: React.ComponentProps<typeof Watchlist> = {
    entries,
    prices: {},
    history: {},
    selected: 'AAPL',
    onSelect: vi.fn(),
    onAdd: vi.fn().mockResolvedValue(undefined),
    onRemove: vi.fn().mockResolvedValue(undefined),
    ...overrides,
  }
  const utils = render(<Watchlist {...props} />)
  return { ...utils, props }
}

describe('Watchlist', () => {
  it('renders a row per ticker with price and change', () => {
    setup()
    expect(screen.getByTestId('watchlist-row-AAPL')).toBeInTheDocument()
    expect(screen.getByTestId('watchlist-row-MSFT')).toBeInTheDocument()
    expect(screen.getByTestId('price-AAPL')).toHaveTextContent('190.00')
    expect(screen.getByTestId('change-AAPL')).toHaveTextContent('+1.06%')
    expect(screen.getByTestId('price-MSFT')).toHaveTextContent('—')
  })

  it('prefers live SSE prices over the REST snapshot', () => {
    setup({ prices: { AAPL: update('AAPL', 195.5, { change_percent: 4 }) } })
    expect(screen.getByTestId('price-AAPL')).toHaveTextContent('195.50')
    expect(screen.getByTestId('change-AAPL')).toHaveTextContent('+4.00%')
  })

  it('flashes green on an uptick, red on a downtick, and clears after 500ms', () => {
    vi.useFakeTimers()
    try {
      const { rerender, props } = setup({ prices: { AAPL: update('AAPL', 190) } })
      const price = () => screen.getByTestId('price-AAPL')
      expect(price()).not.toHaveClass('flash-up')

      rerender(<Watchlist {...props} prices={{ AAPL: update('AAPL', 191) }} />)
      act(() => {
        vi.advanceTimersByTime(20)
      })
      expect(price()).toHaveClass('flash-up')
      act(() => {
        vi.advanceTimersByTime(500)
      })
      expect(price()).not.toHaveClass('flash-up')

      rerender(<Watchlist {...props} prices={{ AAPL: update('AAPL', 189) }} />)
      act(() => {
        vi.advanceTimersByTime(20)
      })
      expect(price()).toHaveClass('flash-down')
      act(() => {
        vi.advanceTimersByTime(500)
      })
      expect(price()).not.toHaveClass('flash-down')
    } finally {
      vi.useRealTimers()
    }
  })

  it('does not flash when the price is unchanged', () => {
    const { rerender, props } = setup({ prices: { AAPL: update('AAPL', 190) } })
    rerender(<Watchlist {...props} prices={{ AAPL: update('AAPL', 190) }} />)
    expect(screen.getByTestId('price-AAPL').className).not.toMatch(/flash-/)
  })

  it('adds an upper-cased ticker and clears the input', async () => {
    const user = userEvent.setup()
    const { props } = setup()
    await user.type(screen.getByTestId('watchlist-add-input'), 'pypl')
    await user.click(screen.getByTestId('watchlist-add-button'))
    expect(props.onAdd).toHaveBeenCalledWith('PYPL')
    await waitFor(() => expect(screen.getByTestId('watchlist-add-input')).toHaveValue(''))
  })

  it('shows the error when adding fails', async () => {
    const user = userEvent.setup()
    setup({ onAdd: vi.fn().mockRejectedValue(new Error('Unknown ticker')) })
    await user.type(screen.getByTestId('watchlist-add-input'), 'ZZZZ')
    await user.click(screen.getByTestId('watchlist-add-button'))
    expect(await screen.findByTestId('watchlist-error')).toHaveTextContent('Unknown ticker')
  })

  it('removes a ticker without selecting it', async () => {
    const user = userEvent.setup()
    const { props } = setup()
    await user.click(screen.getByTestId('watchlist-remove-MSFT'))
    expect(props.onRemove).toHaveBeenCalledWith('MSFT')
    expect(props.onSelect).not.toHaveBeenCalled()
  })

  it('selects a ticker on row click', async () => {
    const user = userEvent.setup()
    const { props } = setup()
    await user.click(screen.getByTestId('watchlist-row-MSFT'))
    expect(props.onSelect).toHaveBeenCalledWith('MSFT')
  })

  it('renders sparklines once there is history', () => {
    const { container } = setup({
      history: { AAPL: [{ t: 1, p: 1 }, { t: 2, p: 2 }, { t: 3, p: 1.5 }] },
    })
    expect(container.querySelector('[data-testid="watchlist-row-AAPL"] svg.recharts-surface')).not.toBeNull()
  })
})
