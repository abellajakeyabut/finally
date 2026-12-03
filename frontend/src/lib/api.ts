import type { ChatResponse, Portfolio, Snapshot, TradeRequest, TradeResult } from "./types";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiError(0, "Cannot reach the server");
  }
  if (!res.ok) {
    let message = res.status === 404 ? "Endpoint not available" : `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string" && body.detail !== "Not Found") message = body.detail;
      else if (Array.isArray(body?.detail) && body.detail[0]?.msg) message = body.detail[0].msg;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, message);
  }
  const text = await res.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

/** Accepts `[{ticker,...}]`, `["AAPL"]`, or `{watchlist: [...]}`. */
export function parseWatchlist(body: unknown): string[] {
  const wrapped = (body as { watchlist?: unknown } | null)?.watchlist;
  const list: unknown[] = Array.isArray(body) ? body : Array.isArray(wrapped) ? wrapped : [];
  return list
    .map((x) => (typeof x === "string" ? x : (x as { ticker?: unknown } | null)?.ticker))
    .filter((t): t is string => typeof t === "string" && t.length > 0);
}

export const api = {
  getWatchlist: async () => parseWatchlist(await request<unknown>("/api/watchlist")),
  addTicker: (ticker: string) =>
    request<unknown>("/api/watchlist", { method: "POST", body: JSON.stringify({ ticker }) }),
  removeTicker: (ticker: string) =>
    request<unknown>(`/api/watchlist/${encodeURIComponent(ticker)}`, { method: "DELETE" }),
  getPortfolio: () => request<Portfolio>("/api/portfolio"),
  getHistory: async (): Promise<Snapshot[]> => {
    const body = await request<Snapshot[] | { snapshots?: Snapshot[] }>("/api/portfolio/history");
    return Array.isArray(body) ? body : (body?.snapshots ?? []);
  },
  trade: (t: TradeRequest) =>
    request<TradeResult | undefined>("/api/portfolio/trade", {
      method: "POST",
      body: JSON.stringify(t),
    }),
  chat: (message: string) =>
    request<ChatResponse>("/api/chat", { method: "POST", body: JSON.stringify({ message }) }),
};
