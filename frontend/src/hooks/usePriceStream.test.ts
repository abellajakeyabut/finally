import { act, renderHook } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { appendPoint, applyBatch, HISTORY_LIMIT, usePriceStream } from './usePriceStream'
import { MockEventSource, update } from '../test/mocks'

describe('ring buffer', () => {
  it('caps history at the limit', () => {
    let buf = appendPoint(undefined, { t: 0, p: 1 })
    for (let i = 1; i < HISTORY_LIMIT + 50; i++) buf = appendPoint(buf, { t: i, p: i })
    expect(buf).toHaveLength(HISTORY_LIMIT)
    expect(buf[buf.length - 1].t).toBe(HISTORY_LIMIT + 49)
  })

  it('skips duplicate points', () => {
    const buf = appendPoint([{ t: 1, p: 5 }], { t: 1, p: 5 })
    expect(buf).toHaveLength(1)
  })

  it('applyBatch merges prices and appends history', () => {
    let s = applyBatch({ prices: {}, history: {} }, [update('AAPL', 100, { timestamp: 1 }), update('MSFT', 300, { timestamp: 1 })])
    s = applyBatch(s, [update('AAPL', 101, { timestamp: 2 })])
    expect(s.prices.AAPL.price).toBe(101)
    expect(s.history.AAPL.map((p) => p.p)).toEqual([100, 101])
    expect(s.history.MSFT).toHaveLength(1)
  })
})

describe('usePriceStream', () => {
  beforeEach(() => MockEventSource.install())

  it('opens one EventSource and maps states to connection status', () => {
    const { result } = renderHook(() => usePriceStream())
    expect(MockEventSource.instances).toHaveLength(1)
    expect(MockEventSource.latest().url).toBe('/api/stream/prices')
    expect(result.current.status).toBe('reconnecting')

    act(() => MockEventSource.latest().open())
    expect(result.current.status).toBe('connected')

    act(() => MockEventSource.latest().fail(MockEventSource.CONNECTING))
    expect(result.current.status).toBe('reconnecting')

    act(() => MockEventSource.latest().fail(MockEventSource.CLOSED))
    expect(result.current.status).toBe('disconnected')
  })

  it('reconnects with a new EventSource after the stream closes', () => {
    vi.useFakeTimers()
    try {
      renderHook(() => usePriceStream())
      act(() => MockEventSource.latest().fail(MockEventSource.CLOSED))
      act(() => {
        vi.advanceTimersByTime(3500)
      })
      expect(MockEventSource.instances).toHaveLength(2)
    } finally {
      vi.useRealTimers()
    }
  })

  it('accumulates batched price events', () => {
    const { result } = renderHook(() => usePriceStream())
    act(() => {
      MockEventSource.latest().open()
      MockEventSource.latest().emit([update('AAPL', 190, { timestamp: 1 })])
      MockEventSource.latest().emit([update('AAPL', 191, { timestamp: 2 })])
    })
    expect(result.current.prices.AAPL.price).toBe(191)
    expect(result.current.history.AAPL).toHaveLength(2)
  })

  it('closes the EventSource on unmount', () => {
    const { unmount } = renderHook(() => usePriceStream())
    const es = MockEventSource.latest()
    unmount()
    expect(es.close).toHaveBeenCalled()
  })
})
