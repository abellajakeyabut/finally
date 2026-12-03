"use client";

// Thin wrapper around TradingView Lightweight Charts (canvas). Loaded with
// next/dynamic + ssr:false because the library needs a real DOM.

import {
  AreaSeries,
  ColorType,
  CrosshairMode,
  createChart,
  type IChartApi,
  type ISeriesApi,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useRef } from "react";

export interface ChartPoint {
  time: number; // Unix seconds, may be fractional
  value: number;
}

/** Whole-second buckets (the library needs unique ascending times); last value wins. */
export function toSeconds(points: ChartPoint[]): { time: UTCTimestamp; value: number }[] {
  const out: { time: UTCTimestamp; value: number }[] = [];
  for (const p of points) {
    const t = Math.floor(p.time) as UTCTimestamp;
    const last = out[out.length - 1];
    if (last && t < last.time) continue;
    if (last && last.time === t) last.value = p.value;
    else out.push({ time: t, value: p.value });
  }
  return out;
}

function withAlpha(hex: string, alpha: number): string {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
}

const timeLabel = (t: Time) =>
  new Date((t as number) * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });

interface LineChartProps {
  data: ChartPoint[];
  color: string;
}

export default function LineChart({ data, color }: LineChartProps) {
  const el = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const series = useRef<ISeriesApi<"Area"> | null>(null);

  useEffect(() => {
    if (!el.current) return;
    const c = createChart(el.current, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: "#8b949e",
        fontSize: 11,
        attributionLogo: false,
      },
      grid: { vertLines: { color: "#1c232d" }, horzLines: { color: "#1c232d" } },
      rightPriceScale: { borderColor: "#2a313c" },
      timeScale: {
        borderColor: "#2a313c",
        timeVisible: true,
        secondsVisible: true,
        // Sessions are short, so minute-only labels would all read the same.
        tickMarkFormatter: (t: Time) => timeLabel(t),
      },
      localization: { timeFormatter: (t: Time) => timeLabel(t) },
      crosshair: { mode: CrosshairMode.Normal },
      // The view always fits the whole series, so panning/zooming would just snap back.
      handleScroll: false,
      handleScale: false,
    });
    series.current = c.addSeries(AreaSeries, { lineWidth: 2, priceLineVisible: true });
    chart.current = c;
    return () => {
      c.remove();
      chart.current = null;
      series.current = null;
    };
  }, []);

  useEffect(() => {
    series.current?.applyOptions({
      lineColor: color,
      topColor: withAlpha(color, 0.28),
      bottomColor: withAlpha(color, 0.02),
    });
  }, [color]);

  useEffect(() => {
    // The series is small (≤ ~1200 points), so replacing it and refitting on
    // every tick is cheap and always shows the whole session.
    series.current?.setData(toSeconds(data));
    chart.current?.timeScale().fitContent();
  }, [data]);

  return <div ref={el} className="h-full w-full" />;
}
