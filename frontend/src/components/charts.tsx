"use client";

import dynamic from "next/dynamic";
import { useMemo } from "react";
import { formatPercent, formatPrice, formatSignedUsd, formatUsd, signClass } from "../lib/format";
import type { PricePoint, Quote, Snapshot } from "../lib/types";
import { EmptyState, Panel } from "./Panel";

const LineChart = dynamic(() => import("./LineChart"), { ssr: false });

const UP = "#3fb950";
const DOWN = "#f85149";
const BLUE = "#209dd7";

export function PriceChart({
  ticker,
  quote,
  points,
}: {
  ticker: string | null;
  quote: Quote | undefined;
  points: PricePoint[] | undefined;
}) {
  const data = useMemo(() => (points ?? []).map((p) => ({ time: p.time, value: p.price })), [points]);
  const color = !quote || quote.change === 0 ? BLUE : quote.change > 0 ? UP : DOWN;

  return (
    <Panel
      testId="price-chart"
      className="h-full"
      title={
        <span className="flex items-baseline gap-3 normal-case tracking-normal">
          <span className="text-sm font-bold text-accent">{ticker ?? "—"}</span>
          {quote && (
            <>
              <span className="num text-sm font-semibold text-fg">${formatPrice(quote.price)}</span>
              <span className={`num text-xs ${signClass(quote.change)}`}>
                {formatSignedUsd(quote.change)} ({formatPercent(quote.change_percent)})
              </span>
            </>
          )}
        </span>
      }
      right={<span className="text-[10px] uppercase tracking-wider text-faint">Since page load</span>}
    >
      {data.length > 1 ? (
        <div className="h-full p-1">
          <LineChart data={data} color={color} />
        </div>
      ) : (
        <EmptyState>{ticker ? `Collecting ${ticker} prices…` : "Select a ticker from the watchlist"}</EmptyState>
      )}
    </Panel>
  );
}

export function PnlChart({
  snapshots,
  liveValue,
  unavailable,
}: {
  snapshots: Snapshot[];
  liveValue: number | null;
  unavailable?: boolean;
}) {
  const data = useMemo(() => {
    const pts = snapshots
      .map((s) => ({ time: Date.parse(s.recorded_at) / 1000, value: s.total_value }))
      .filter((p) => Number.isFinite(p.time))
      .sort((a, b) => a.time - b.time);
    if (liveValue != null) pts.push({ time: Date.now() / 1000, value: liveValue });
    return pts;
  }, [snapshots, liveValue]);

  const first = data[0]?.value;
  const last = data[data.length - 1]?.value;
  const delta = first != null && last != null ? last - first : null;
  const color = delta == null || delta === 0 ? BLUE : delta > 0 ? UP : DOWN;

  return (
    <Panel
      testId="pnl-chart"
      title="Portfolio value"
      className="h-full"
      right={
        last != null && (
          <span className="num text-[11px]">
            <span className="text-fg">{formatUsd(last)}</span>{" "}
            <span className={signClass(delta)}>{formatSignedUsd(delta)}</span>
          </span>
        )
      }
    >
      {data.length > 1 ? (
        <div className="h-full p-1" data-points={data.length}>
          <LineChart data={data} color={color} />
        </div>
      ) : (
        <EmptyState>
          {unavailable ? "Portfolio history unavailable" : "Value history appears here as snapshots are recorded"}
        </EmptyState>
      )}
    </Panel>
  );
}
