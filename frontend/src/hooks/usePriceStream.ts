import { useEffect, useRef, useState } from 'react'
import type { ConnectionStatus, PricePoint, PriceUpdate } from '../types'

export const HISTORY_LIMIT = 300
const RETRY_AFTER_CLOSE_MS = 3000

export interface PriceStreamState {
  prices: Record<string, PriceUpdate>
  history: Record<string, PricePoint[]>
  status: ConnectionStatus
}

/** Append a point to a ring buffer, returning a new array capped at `limit`. */
export function appendPoint(buf: PricePoint[] | undefined, point: PricePoint, limit = HISTORY_LIMIT): PricePoint[] {
  const prev = buf ?? []
  const last = prev[prev.length - 1]
  if (last && last.t === point.t && last.p === point.p) return prev
  const next = prev.length >= limit ? prev.slice(prev.length - limit + 1) : prev.slice()
  next.push(point)
  return next
}

/** Merge one batched SSE event into the state. Pure, exported for tests. */
export function applyBatch(
  state: Pick<PriceStreamState, 'prices' | 'history'>,
  batch: PriceUpdate[],
): Pick<PriceStreamState, 'prices' | 'history'> {
  const prices = { ...state.prices }
  const history = { ...state.history }
  for (const u of batch) {
    if (!u || typeof u.ticker !== 'string' || typeof u.price !== 'number') continue
    prices[u.ticker] = u
    history[u.ticker] = appendPoint(history[u.ticker], { t: u.timestamp, p: u.price })
  }
  return { prices, history }
}

/**
 * A single EventSource on /api/stream/prices (DECISIONS.md §7).
 * onopen → connected; onerror while CONNECTING → reconnecting; CLOSED → disconnected
 * (then we open a fresh EventSource after a short delay).
 */
export function usePriceStream(url = '/api/stream/prices'): PriceStreamState {
  const [status, setStatus] = useState<ConnectionStatus>('reconnecting')
  const [data, setData] = useState<Pick<PriceStreamState, 'prices' | 'history'>>({ prices: {}, history: {} })
  const esRef = useRef<EventSource | null>(null)

  useEffect(() => {
    let disposed = false
    let retryTimer: ReturnType<typeof setTimeout> | undefined

    const connect = () => {
      if (disposed) return
      const es = new EventSource(url)
      esRef.current = es
      es.onopen = () => setStatus('connected')
      es.onmessage = (ev: MessageEvent) => {
        let batch: unknown
        try {
          batch = JSON.parse(ev.data)
        } catch {
          return
        }
        if (!Array.isArray(batch)) return
        setStatus('connected')
        setData((prev) => applyBatch(prev, batch as PriceUpdate[]))
      }
      es.onerror = () => {
        if (es.readyState === EventSource.CLOSED) {
          setStatus('disconnected')
          es.close()
          retryTimer = setTimeout(connect, RETRY_AFTER_CLOSE_MS)
        } else {
          setStatus('reconnecting')
        }
      }
    }

    connect()
    return () => {
      disposed = true
      if (retryTimer) clearTimeout(retryTimer)
      esRef.current?.close()
    }
  }, [url])

  return { ...data, status }
}
