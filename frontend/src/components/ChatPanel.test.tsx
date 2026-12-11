import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { ChatPanel } from './ChatPanel'
import { ApiError } from '../lib/api'
import type { ChatResponse } from '../types'

function deferred<T>() {
  let resolve!: (v: T) => void
  let reject!: (e: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

function setup(props: Partial<React.ComponentProps<typeof ChatPanel>> = {}) {
  const all: React.ComponentProps<typeof ChatPanel> = {
    send: vi.fn(),
    loadHistory: vi.fn().mockResolvedValue([]),
    onActions: vi.fn(),
    collapsed: false,
    onToggle: vi.fn(),
    ...props,
  }
  render(<ChatPanel {...all} />)
  return all
}

describe('ChatPanel', () => {
  it('shows a loading indicator, then the reply with inline actions', async () => {
    const user = userEvent.setup()
    const d = deferred<ChatResponse>()
    const props = setup({ send: vi.fn().mockReturnValue(d.promise) })

    await user.type(screen.getByTestId('chat-input'), 'buy 5 NVDA')
    await user.click(screen.getByTestId('chat-send'))

    expect(screen.getByTestId('chat-loading')).toBeInTheDocument()
    const msgs = screen.getAllByTestId('chat-message')
    expect(msgs).toHaveLength(1)
    expect(msgs[0]).toHaveAttribute('data-role', 'user')
    expect(msgs[0]).toHaveTextContent('buy 5 NVDA')

    d.resolve({
      message: 'Done — bought 5 NVDA.',
      actions: {
        watchlist_changes: [{ ticker: 'PYPL', action: 'add', status: 'executed' }],
        trades: [
          { ticker: 'NVDA', side: 'buy', quantity: 5, status: 'executed', price: 875.2 },
          { ticker: 'TSLA', side: 'sell', quantity: 100, status: 'failed', error: 'Insufficient shares: you hold 0 TSLA' },
        ],
      },
    })

    await waitFor(() => expect(screen.queryByTestId('chat-loading')).not.toBeInTheDocument())
    const assistant = screen.getAllByTestId('chat-message')[1]
    expect(assistant).toHaveAttribute('data-role', 'assistant')
    expect(assistant).toHaveTextContent('Done — bought 5 NVDA.')

    const actions = screen.getAllByTestId('chat-action')
    expect(actions).toHaveLength(3)
    expect(actions[0]).toHaveTextContent('Added PYPL to watchlist')
    expect(actions[1]).toHaveTextContent('Bought 5 NVDA @ 875.20')
    expect(actions[1]).toHaveAttribute('data-status', 'executed')
    expect(actions[2]).toHaveTextContent('Insufficient shares: you hold 0 TSLA')
    expect(actions[2]).toHaveAttribute('data-status', 'failed')
    expect(props.onActions).toHaveBeenCalledTimes(1)
  })

  it('shows an error bubble when the assistant is unavailable (502)', async () => {
    const user = userEvent.setup()
    const detail = 'The AI assistant is unavailable right now. Please try again.'
    setup({ send: vi.fn().mockRejectedValue(new ApiError(502, detail)) })
    await user.type(screen.getByTestId('chat-input'), 'hello')
    await user.click(screen.getByTestId('chat-send'))
    const err = await screen.findByText(detail)
    expect(err.closest('[data-testid="chat-message"]')).toHaveAttribute('data-role', 'error')
    expect(screen.queryByTestId('chat-loading')).not.toBeInTheDocument()
  })

  it('restores history from the server', async () => {
    setup({
      loadHistory: vi.fn().mockResolvedValue([
        { id: '1', role: 'user', content: 'buy AAPL', actions: null, created_at: '' },
        {
          id: '2',
          role: 'assistant',
          content: 'Mock: buying 1 AAPL.',
          actions: { watchlist_changes: [], trades: [{ ticker: 'AAPL', side: 'buy', quantity: 1, status: 'executed', price: 190 }] },
          created_at: '',
        },
      ]),
    })
    await waitFor(() => expect(screen.getAllByTestId('chat-message')).toHaveLength(2))
    expect(screen.getAllByTestId('chat-message')[1]).toHaveAttribute('data-role', 'assistant')
    expect(screen.getByTestId('chat-action')).toHaveTextContent('Bought 1 AAPL @ 190.00')
  })

  it('collapses to a narrow rail', async () => {
    const user = userEvent.setup()
    const onToggle = vi.fn()
    render(<ChatPanel send={vi.fn()} loadHistory={vi.fn().mockResolvedValue([])} collapsed onToggle={onToggle} />)
    expect(screen.queryByTestId('chat-input')).not.toBeInTheDocument()
    await user.click(screen.getByTestId('chat-toggle'))
    expect(onToggle).toHaveBeenCalled()
  })
})
