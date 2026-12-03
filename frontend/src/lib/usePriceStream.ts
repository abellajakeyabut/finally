"use client";

import { useEffect, useState } from "react";
import type { ConnectionStatus, PricePoint, Quote } from "./types";

export const HISTORY_LIMIT = 1200; // ~10 minutes at 500 ms ticks

export interface PriceState {
  quotes: Record<string, Quote>;
  history: Record<string, PricePoint[]>;
}

/** Merge one SSE batch into state. Pure, so it is unit-testable. */
export function applyBatch(state: PriceState, batch: Quote[]): PriceState {
  let quotes: Record<string, Quote> | null = null;
  let history: Record<string, PricePoint[]> | null = null;
  for (const q of batch) {
    if (!q || typeof q.ticker !== "string" || typeof q.price !== "number") continue;
    const prev = state.quotes[q.ticker];
    if (prev && prev.timestamp === q.timestamp && prev.price === q.price) continue;
    quotes ??= { ...state.quotes };
    quotes[q.ticker] = q;
    const points = (history ?? state.history)[q.ticker] ?? [];
    const last = points[points.length - 1];
    if (last && last.time >= q.timestamp) continue;
    history ??= { ...state.history };
    const next = [...points, { time: q.timestamp, price: q.price }];
    history[q.ticker] = next.length > HISTORY_LIMIT ? next.slice(-HISTORY_LIMIT) : next;
  }
  if (!quotes) return state;
  return { quotes, history: history ?? state.history };
}

/** Subscribes to the SSE price stream. EventSource reconnects on its own. */
export function usePriceStream(url = "/api/stream/prices") {
  const [status, setStatus] = useState<ConnectionStatus>("connecting");
  const [state, setState] = useState<PriceState>({ quotes: {}, history: {} });

  useEffect(() => {
    const es = new EventSource(url);
    es.onopen = () => setStatus("connected");
    es.onerror = () =>
      setStatus(es.readyState === EventSource.CLOSED ? "disconnected" : "reconnecting");
    es.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        const batch: Quote[] = Array.isArray(data) ? data : [data];
        setStatus("connected");
        setState((s) => applyBatch(s, batch));
      } catch {
        /* ignore malformed frames */
      }
    };
    return () => es.close();
  }, [url]);

  return { status, ...state };
}
