"use client";

import { useEffect, useState } from "react";
import { formatUsd } from "../lib/format";
import type { Side, TradeRequest } from "../lib/types";

interface TradeBarProps {
  selected: string | null;
  priceOf: (ticker: string) => number | undefined;
  onTrade: (req: TradeRequest) => Promise<string>;
}

export function TradeBar({ selected, priceOf, onTrade }: TradeBarProps) {
  const [ticker, setTicker] = useState(selected ?? "");
  const [qty, setQty] = useState("");
  const [busy, setBusy] = useState<Side | null>(null);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    if (selected) setTicker(selected);
  }, [selected]);

  const symbol = ticker.trim().toUpperCase();
  const quantity = Number(qty);
  const valid = symbol.length > 0 && Number.isFinite(quantity) && quantity > 0;
  const price = symbol ? priceOf(symbol) : undefined;
  const estimate = valid && price != null ? quantity * price : null;

  async function submit(side: Side) {
    if (!valid || busy) return;
    setBusy(side);
    setResult(null);
    try {
      const text = await onTrade({ ticker: symbol, quantity, side });
      setResult({ ok: true, text });
      setQty("");
    } catch (err) {
      setResult({ ok: false, text: (err as Error).message });
    } finally {
      setBusy(null);
    }
  }

  const input =
    "num rounded-sm border border-border bg-bg px-2 py-1.5 text-xs text-fg placeholder:text-faint focus:border-blue focus:outline-none";

  return (
    <form
      data-testid="trade-bar"
      onSubmit={(e) => e.preventDefault()}
      className="flex flex-wrap items-center gap-2 rounded-sm border border-border bg-panel px-3 py-2"
    >
      <span className="text-[11px] font-semibold uppercase tracking-wider text-muted">Trade</span>
      <input
        aria-label="Trade ticker"
        placeholder="Ticker"
        value={ticker}
        onChange={(e) => setTicker(e.target.value)}
        maxLength={8}
        className={`${input} w-24 uppercase placeholder:normal-case`}
      />
      <input
        aria-label="Quantity"
        placeholder="Qty"
        type="number"
        inputMode="decimal"
        min="0"
        step="any"
        value={qty}
        onChange={(e) => setQty(e.target.value)}
        className={`${input} w-24`}
      />
      <button
        type="button"
        onClick={() => submit("buy")}
        disabled={!valid || busy !== null}
        className="rounded-sm bg-purple px-4 py-1.5 text-xs font-bold text-white hover:bg-purple-hover disabled:opacity-40"
      >
        {busy === "buy" ? "Buying…" : "Buy"}
      </button>
      <button
        type="button"
        onClick={() => submit("sell")}
        disabled={!valid || busy !== null}
        className="rounded-sm border border-purple px-4 py-1.5 text-xs font-bold text-fg hover:bg-purple/25 disabled:opacity-40"
      >
        {busy === "sell" ? "Selling…" : "Sell"}
      </button>
      <span className="num text-[11px] text-faint">
        {estimate != null ? `≈ ${formatUsd(estimate)} at market` : "Market order · instant fill"}
      </span>
      {result && (
        <span
          role="status"
          data-testid="trade-result"
          className={`ml-auto text-xs ${result.ok ? "text-up" : "text-down"}`}
        >
          {result.text}
        </span>
      )}
    </form>
  );
}
