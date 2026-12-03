"use client";

import { useEffect, useRef, useState } from "react";
import { formatPercent, formatUsd } from "../lib/format";
import type { LivePosition } from "../lib/portfolio";
import { squarify } from "../lib/treemap";
import { EmptyState, Panel } from "./Panel";

const NEUTRAL = [45, 51, 59];
const GREEN = [35, 154, 62];
const RED = [218, 54, 51];
const FULL_SCALE_PCT = 5; // |P&L%| at which colour is fully saturated

export function heatColor(pnlPercent: number): string {
  const t = Math.min(Math.abs(pnlPercent) / FULL_SCALE_PCT, 1);
  const target = pnlPercent >= 0 ? GREEN : RED;
  const c = NEUTRAL.map((n, i) => Math.round(n + (target[i] - n) * t));
  return `rgb(${c[0]}, ${c[1]}, ${c[2]})`;
}

function useSize<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const measure = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, size] as const;
}

export function Heatmap({
  positions,
  onSelect,
}: {
  positions: LivePosition[];
  onSelect?: (ticker: string) => void;
}) {
  const [ref, { w, h }] = useSize<HTMLDivElement>();
  // jsdom and the first paint report 0x0; lay out in a nominal box and scale by %.
  const W = w || 400;
  const H = h || 240;
  const rects = squarify(
    positions.map((p) => ({ value: p.marketValue, data: p })),
    W,
    H,
  );

  return (
    <Panel title="Portfolio heatmap" testId="heatmap" className="h-full">
      <div ref={ref} className="relative h-full min-h-40 w-full overflow-hidden">
        {rects.length === 0 ? (
          <EmptyState>No positions yet. Buy something with the trade bar, or ask the AI copilot.</EmptyState>
        ) : (
          rects.map(({ x, y, w: rw, h: rh, data: p }) => (
            <button
              type="button"
              key={p.ticker}
              data-testid={`heatmap-cell-${p.ticker}`}
              onClick={() => onSelect?.(p.ticker)}
              title={`${p.ticker}: ${formatUsd(p.marketValue)} (${(p.weight * 100).toFixed(1)}%), P&L ${formatPercent(p.pnlPercent)}`}
              className={`absolute flex flex-col items-center justify-center overflow-hidden border border-bg text-white transition-colors hover:brightness-110 ${
                p.pnl >= 0 ? "pnl-positive" : "pnl-negative"
              }`}
              style={{
                left: `${(x / W) * 100}%`,
                top: `${(y / H) * 100}%`,
                width: `${(rw / W) * 100}%`,
                height: `${(rh / H) * 100}%`,
                backgroundColor: heatColor(p.pnlPercent),
              }}
            >
              <span className="text-xs font-bold">{p.ticker}</span>
              {rw > 56 && rh > 34 && <span className="num text-[11px] opacity-90">{formatPercent(p.pnlPercent)}</span>}
              {rw > 70 && rh > 52 && (
                <span className="num text-[10px] opacity-70">{(p.weight * 100).toFixed(1)}%</span>
              )}
            </button>
          ))
        )}
      </div>
    </Panel>
  );
}
