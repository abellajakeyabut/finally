import { CartesianGrid, Line, LineChart, ReferenceLine, Tooltip, XAxis, YAxis } from 'recharts'
import type { Snapshot } from '../types'
import { fmtMoney, fmtSignedMoney } from '../lib/format'
import { useElementSize } from '../hooks/useElementSize'
import { Panel } from './Panel'

interface PnlChartProps {
  snapshots: Snapshot[]
  liveTotal: number | null
}

interface Point {
  t: number // ms
  v: number
}

export function buildPnlSeries(snapshots: Snapshot[], liveTotal: number | null, now = Date.now()): Point[] {
  const pts = snapshots
    .map((s) => ({ t: Date.parse(s.recorded_at), v: s.total_value }))
    .filter((p) => Number.isFinite(p.t) && Number.isFinite(p.v))
  if (liveTotal != null && Number.isFinite(liveTotal)) {
    const lastT = pts.length ? pts[pts.length - 1].t : 0
    pts.push({ t: Math.max(now, lastT + 1), v: liveTotal })
  }
  return pts
}

const timeFmt = (ms: number) => new Date(ms).toLocaleTimeString('en-US', { hour12: false, hour: '2-digit', minute: '2-digit' })

export function PnlChart({ snapshots, liveTotal }: PnlChartProps) {
  const [ref, size] = useElementSize<HTMLDivElement>({ width: 360, height: 200 })
  const series = buildPnlSeries(snapshots, liveTotal)
  const base = series.length ? series[0].v : 0
  const last = series.length ? series[series.length - 1].v : 0
  const delta = last - base
  const color = delta >= 0 ? '#3fb950' : '#f85149'

  return (
    <Panel
      title="Portfolio Value"
      testId="pnl-chart"
      className="h-full"
      right={
        series.length > 0 ? (
          <span className={`num text-xs ${delta > 0 ? 'text-up' : delta < 0 ? 'text-down' : 'text-muted'}`}>
            {fmtSignedMoney(delta)}
          </span>
        ) : null
      }
    >
      <div ref={ref} className="h-full w-full" data-points={snapshots.length}>
        {series.length === 0 ? (
          <div className="flex h-full items-center justify-center text-xs text-muted">No history yet</div>
        ) : (
          <LineChart width={size.width} height={size.height} data={series} margin={{ top: 12, right: 4, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="#30363d" strokeDasharray="2 4" vertical={false} />
            <XAxis
              dataKey="t"
              type="number"
              scale="time"
              domain={['dataMin', 'dataMax']}
              tickFormatter={timeFmt}
              stroke="#8b949e"
              tick={{ fontSize: 10 }}
              tickLine={false}
              axisLine={{ stroke: '#30363d' }}
              minTickGap={40}
            />
            <YAxis
              orientation="right"
              domain={['auto', 'auto']}
              tickFormatter={(v: number) => `$${Math.round(v).toLocaleString('en-US')}`}
              stroke="#8b949e"
              tick={{ fontSize: 10 }}
              tickLine={false}
              axisLine={false}
              width={64}
            />
            <Tooltip
              contentStyle={{ background: '#161b22', border: '1px solid #30363d', borderRadius: 4, fontSize: 12 }}
              labelStyle={{ color: '#8b949e' }}
              labelFormatter={(v) => new Date(Number(v)).toLocaleTimeString('en-US', { hour12: false })}
              formatter={(v) => [fmtMoney(Number(v)), 'Value']}
            />
            <ReferenceLine y={base} stroke="#ecad0a" strokeDasharray="4 4" strokeOpacity={0.5} />
            <Line
              type="monotone"
              dataKey="v"
              stroke={color}
              strokeWidth={1.75}
              dot={series.length < 3 ? { r: 3, fill: color } : false}
              isAnimationActive={false}
            />
          </LineChart>
        )}
      </div>
    </Panel>
  )
}
