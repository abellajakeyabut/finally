// Wire types. See planning/FRONTEND_API_CONTRACT.md for the shapes the backend
// is expected to return.

export type Direction = "up" | "down" | "flat";

/** One quote, exactly as PriceUpdate.to_dict() sends it over SSE. */
export interface Quote {
  ticker: string;
  price: number;
  previous_price: number;
  open_price: number;
  change: number;
  change_percent: number;
  direction: Direction;
  timestamp: number; // Unix seconds
}

export interface PricePoint {
  time: number; // Unix seconds
  price: number;
}

export type ConnectionStatus = "connecting" | "connected" | "reconnecting" | "disconnected";

export interface Position {
  ticker: string;
  quantity: number;
  avg_cost: number;
  current_price?: number | null;
}

export interface Portfolio {
  cash_balance: number;
  positions: Position[];
  total_value?: number;
}

export interface Snapshot {
  total_value: number;
  recorded_at: string; // ISO timestamp
}

export type Side = "buy" | "sell";

export interface TradeRequest {
  ticker: string;
  quantity: number;
  side: Side;
}

export interface TradeResult {
  ticker?: string;
  side?: Side;
  quantity?: number;
  price?: number;
}

export interface ChatTradeAction extends TradeRequest {
  status?: "executed" | "failed";
  price?: number | null;
  error?: string | null;
}

export interface ChatWatchlistAction {
  ticker: string;
  action: "add" | "remove";
  status?: "executed" | "failed";
  error?: string | null;
}

export interface ChatResponse {
  message: string;
  trades?: ChatTradeAction[];
  watchlist_changes?: ChatWatchlistAction[];
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  trades?: ChatTradeAction[];
  watchlist_changes?: ChatWatchlistAction[];
  error?: boolean;
}
