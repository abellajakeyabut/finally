import { Treemap } from 'recharts'
import type { TreemapNode } from 'recharts'
import type { LivePosition } from '../lib/portfolio'
import { fmtPct } from '../lib/format'
import { useElementSize } from '../hooks/useElementSize'
import { Panel } from './Panel'

interface HeatmapProps {
  positions: LivePosition[]
  onSelect?: (ticker: string) => void
}

/** Colour for a P&L percentage: green for profit, red for loss, intensity saturating at ±3%. */
export function heatColor(pct: number): string {
  const intensity = Math.min(Math.abs(pct) / 3, 1)
  const alpha = 0.3 + intensity * 0.6
  return pct >= 0 ? `rgba(46, 160, 67, ${alpha.toFixed(3)})` : `rgba(218, 54, 51, ${alpha.toFixed(3)})`
}

export const pnlClass = (pct: number) => (pct >= 0 ? 'pnl-positive' : 'pnl-negative')

function Cell(props: TreemapNode & { onSelect?: (t: string) => void }) {
  const { x, y, width, height, depth, name, onSelect } = props
  if (depth !== 1) return <g />
  const pct = Number(props.pnlPct ?? 0)
  const showLabel = width > 36 && height > 22
  const showPct = width > 48 && height > 38
  return (
    <g
      data-testid={`heatmap-cell-${name}`}
      className={pnlClass(pct)}
      onClick={() => onSelect?.(name)}
      style={{ cursor: onSelect ? 'pointer' : undefined }}
    >
      <rect x={x} y={y} width={width} height={height} fill={heatColor(pct)} stroke="#0d1117" strokeWidth={2} rx={3} />
      {showLabel && (
        <text x={x + width / 2} y={y + height / 2 - (showPct ? 6 : 0)} textAnchor="middle" dominantBaseline="middle" fill="#e6edf3" fontSize={12} fontWeight={700}>
          {name}
        </text>
      )}
      {showPct && (
        <text x={x + width / 2} y={y + height / 2 + 10} textAnchor="middle" dominantBaseline="middle" fill="#e6edf3" fillOpacity={0.85} fontSize={11} fontFamily="ui-monospace, monospace">
          {fmtPct(pct)}
        </text>
      )}
    </g>
  )
}

export function Heatmap({ positions, onSelect }: HeatmapProps) {
  const [ref, size] = useElementSize<HTMLDivElement>({ width: 360, height: 200 })
  const data = positions
    .filter((p) => p.market_value > 0)
    .map((p) => ({ name: p.ticker, size: p.market_value, pnlPct: p.unrealized_pnl_percent }))

  return (
    <Panel title="Portfolio Heatmap" className="h-full" testId="heatmap">
      <div ref={ref} className="h-full w-full">
        {data.length === 0 ? (
          <div className="flex h-full items-center justify-center text-xs text-muted">No positions yet</div>
        ) : (
          <Treemap
            width={size.width}
            height={size.height}
            data={data}
            dataKey="size"
            nameKey="name"
            isAnimationActive={false}
            content={(node: TreemapNode) => <Cell {...node} onSelect={onSelect} />}
          />
        )}
      </div>
    </Panel>
  )
}
