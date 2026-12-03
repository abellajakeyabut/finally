"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { formatPercent, formatPrice, signClass } from "../lib/format";
import type { PricePoint, Quote } from "../lib/types";
import { Panel } from "./Panel";
import { Sparkline } from "./Sparkline";

export const FLASH_MS = 120; // highlight hold time; the CSS fade adds ~600 ms

/** Price that flashes green/red for a moment whenever it changes. */
export function FlashPrice({ price }: { price: number | undefined }) {
  const [flash, setFlash] = useState<"up" | "down" | null>(null);
  const prev = useRef<number | undefined>(price);

  useEffect(() => {
    const before = prev.current;
    prev.current = price;
    if (price === undefined || before === undefined || price === before) return;
    setFlash(price > before ? "up" : "down");
    const t = setTimeout(() => setFlash(null), FLASH_MS);
    return () => clearTimeout(t);
  }, [price]);

  return (
    <span
      className={`num flash px-1 ${flash ? `flash-${flash}` : ""}`}
      data-testid="flash-price"
      data-flash={flash ?? undefined}
    >
      {formatPrice(price)}
    </span>
  );
}

interface WatchlistProps {
  tickers: string[];
  quotes: Record<string, Quote>;
  history: Record<string, PricePoint[]>;
  selected: string | null;
  onSelect: (ticker: string) => void;
  onAdd: (ticker: string) => Promise<void>;
  onRemove: (ticker: string) => Promise<void>;
  notice?: string | null;
}

export function Watchlist({ tickers, quotes, history, selected, onSelect, onAdd, onRemove, notice }: WatchlistProps) {
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const ticker = input.trim().toUpperCase();
    if (!ticker) return;
    setBusy(true);
    setError(null);
    try {
      await onAdd(ticker);
      setInput("");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function remove(ticker: string) {
    setError(null);
    try {
      await onRemove(ticker);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <Panel
      title="Watchlist"
      right={<span className="num text-[11px] text-faint">{tickers.length}</span>}
      className="h-full"
      bodyClassName="flex flex-col"
      testId="watchlist"
    >
      <form onSubmit={submit} className="flex shrink-0 gap-1.5 border-b border-border p-2">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Add ticker (e.g. PYPL)"
          aria-label="Ticker to add"
          maxLength={8}
          className="num min-w-0 flex-1 rounded-sm border border-border bg-bg px-2 py-1 text-xs uppercase text-fg placeholder:normal-case placeholder:text-faint focus:border-blue focus:outline-none"
        />
        <button
          type="submit"
          disabled={busy || !input.trim()}
          className="rounded-sm bg-purple px-3 py-1 text-xs font-semibold text-white hover:bg-purple-hover disabled:opacity-40"
        >
          Add
        </button>
      </form>
      {error && (
        <p role="alert" className="shrink-0 border-b border-border px-3 py-1.5 text-[11px] text-down">
          {error}
        </p>
      )}
      {notice && <p className="shrink-0 border-b border-border px-3 py-1.5 text-[11px] text-accent/80">{notice}</p>}
      <div className="grid shrink-0 grid-cols-[1fr_auto_4.5rem_80px_1rem] gap-2 px-3 py-1 text-[10px] uppercase tracking-wider text-faint">
        <span>Symbol</span>
        <span className="text-right">Last</span>
        <span className="text-right">Chg</span>
        <span />
        <span />
      </div>
      <ul className="min-h-0 flex-1 overflow-y-auto">
        {tickers.map((t) => {
          const q = quotes[t];
          const active = t === selected;
          return (
            <li
              key={t}
              data-testid={`watchlist-row-${t}`}
              onClick={() => onSelect(t)}
              className={`group grid cursor-pointer grid-cols-[1fr_auto_4.5rem_80px_1rem] items-center gap-2 border-l-2 px-3 py-1.5 text-xs ${
                active ? "border-accent bg-panel-2" : "border-transparent hover:bg-panel-2/60"
              }`}
            >
              <span className={`font-semibold ${active ? "text-accent" : "text-fg"}`}>{t}</span>
              <span className="text-right">
                <FlashPrice price={q?.price} />
              </span>
              <span className={`num text-right ${signClass(q?.change_percent)}`}>
                {formatPercent(q?.change_percent)}
              </span>
              <Sparkline points={history[t]} />
              <button
                type="button"
                aria-label={`Remove ${t}`}
                onClick={(e) => {
                  e.stopPropagation();
                  remove(t);
                }}
                className="text-faint opacity-0 hover:text-down focus:opacity-100 group-hover:opacity-100"
              >
                ×
              </button>
            </li>
          );
        })}
        {!tickers.length && <li className="px-3 py-6 text-center text-xs text-faint">Waiting for tickers…</li>}
      </ul>
    </Panel>
  );
}
