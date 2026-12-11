import type {
  ChatMessage,
  ChatResponse,
  Portfolio,
  Side,
  Snapshot,
  TradeResponse,
  WatchlistEntry,
} from '../types'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    })
  } catch {
    throw new ApiError(0, 'Network error: unable to reach the server.')
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const body = await res.json()
      if (typeof body?.detail === 'string') detail = body.detail
      else if (Array.isArray(body?.detail) && body.detail[0]?.msg) detail = String(body.detail[0].msg)
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail)
  }
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

export const api = {
  getPortfolio: () => request<Portfolio>('/api/portfolio'),
  getHistory: () => request<Snapshot[]>('/api/portfolio/history'),
  trade: (ticker: string, quantity: number, side: Side) =>
    request<TradeResponse>('/api/portfolio/trade', {
      method: 'POST',
      body: JSON.stringify({ ticker, quantity, side }),
    }),
  getWatchlist: () => request<WatchlistEntry[]>('/api/watchlist'),
  addWatch: (ticker: string) =>
    request<WatchlistEntry>('/api/watchlist', { method: 'POST', body: JSON.stringify({ ticker }) }),
  removeWatch: (ticker: string) =>
    request<void>(`/api/watchlist/${encodeURIComponent(ticker)}`, { method: 'DELETE' }),
  chat: (message: string) =>
    request<ChatResponse>('/api/chat', { method: 'POST', body: JSON.stringify({ message }) }),
  getChatHistory: () => request<ChatMessage[]>('/api/chat/history'),
}
