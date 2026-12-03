import type { PricePoint } from "../lib/types";

const MAX_POINTS = 120;

export function Sparkline({
  points,
  width = 80,
  height = 24,
}: {
  points: PricePoint[] | undefined;
  width?: number;
  height?: number;
}) {
  const pts = (points ?? []).slice(-MAX_POINTS);
  if (pts.length < 2) {
    return (
      <svg width={width} height={height} aria-hidden className="block">
        <line x1={0} x2={width} y1={height / 2} y2={height / 2} stroke="#2a313c" strokeDasharray="2 3" />
      </svg>
    );
  }
  let min = Infinity,
    max = -Infinity;
  for (const p of pts) {
    min = Math.min(min, p.price);
    max = Math.max(max, p.price);
  }
  const range = max - min || 1;
  const coords = pts
    .map((p, i) => {
      const x = (i / (pts.length - 1)) * width;
      const y = height - 1 - ((p.price - min) / range) * (height - 2);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  const up = pts[pts.length - 1].price >= pts[0].price;
  return (
    <svg width={width} height={height} aria-hidden className="block" data-testid="sparkline">
      <polyline
        points={coords}
        fill="none"
        stroke={up ? "#3fb950" : "#f85149"}
        strokeWidth={1.25}
        strokeLinejoin="round"
      />
    </svg>
  );
}
