import { vi } from 'vitest'
import type { PriceUpdate } from '../types'

/** Controllable stand-in for the browser EventSource. */
export class MockEventSource {
  static CONNECTING = 0
  static OPEN = 1
  static CLOSED = 2
  static instances: MockEventSource[] = []

  url: string
  readyState = MockEventSource.CONNECTING
  onopen: ((ev: Event) => void) | null = null
  onmessage: ((ev: MessageEvent) => void) | null = null
  onerror: ((ev: Event) => void) | null = null
  close = vi.fn(() => {
    this.readyState = MockEventSource.CLOSED
  })

  constructor(url: string) {
    this.url = url
    MockEventSource.instances.push(this)
  }

  open() {
    this.readyState = MockEventSource.OPEN
    this.onopen?.(new Event('open'))
  }
  emit(batch: PriceUpdate[]) {
    this.onmessage?.(new MessageEvent('message', { data: JSON.stringify(batch) }))
  }
  fail(state: number) {
    this.readyState = state
    this.onerror?.(new Event('error'))
  }
  static latest() {
    return MockEventSource.instances[MockEventSource.instances.length - 1]
  }
  static install() {
    MockEventSource.instances = []
    vi.stubGlobal('EventSource', MockEventSource)
  }
}

export function update(ticker: string, price: number, extra: Partial<PriceUpdate> = {}): PriceUpdate {
  return {
    ticker,
    price,
    previous_price: price,
    open_price: 100,
    timestamp: Date.now() / 1000,
    change_percent: ((price - 100) / 100) * 100,
    direction: 'flat',
    ...extra,
  }
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(status === 204 ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}
