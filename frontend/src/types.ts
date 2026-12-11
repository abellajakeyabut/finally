export type Direction = 'up' | 'down' | 'flat'

/** One element of the batched SSE event (MARKET_INTERFACE.md §9). */
export interface PriceUpdate {
  ticker: string
  price: number
  previous_price: number
  open_price: number
  timestamp: number
  change_percent: number
  direction: Direction
}

export interface PricePoint {
  t: number // unix seconds
  p: number
}

export interface WatchlistEntry {
  ticker: string
  price: number | null
  previous_price: number | null
  open_price: number | null
  change_percent: number | null
  direction: Direction | null
}

export interface Position {
  ticker: string
  quantity: number
  avg_cost: number
  current_price: number
  market_value: number
  unrealized_pnl: number
  unrealized_pnl_percent: number
}

export interface Portfolio {
  cash_balance: number
  positions: Position[]
  positions_value: number
  total_value: number
  unrealized_pnl: number
}

export type Side = 'buy' | 'sell'

export interface Trade {
  id: string
  ticker: string
  side: Side
  quantity: number
  price: number
  executed_at: string
}

export interface TradeResponse {
  trade: Trade
  cash_balance: number
}

export interface Snapshot {
  total_value: number
  recorded_at: string
}

export type ActionStatus = 'executed' | 'failed'

export interface WatchlistAction {
  ticker: string
  action: 'add' | 'remove'
  status: ActionStatus
  error?: string
}

export interface TradeAction {
  ticker: string
  side: Side
  quantity: number
  status: ActionStatus
  price?: number
  error?: string
}

export interface ChatActions {
  watchlist_changes: WatchlistAction[]
  trades: TradeAction[]
}

export interface ChatResponse {
  message: string
  actions: ChatActions
}

export type ChatRole = 'user' | 'assistant' | 'error'

export interface ChatMessage {
  id: string
  role: ChatRole
  content: string
  actions: ChatActions | null
  created_at?: string
}

export type ConnectionStatus = 'connected' | 'reconnecting' | 'disconnected'
