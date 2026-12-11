import { Area, AreaChart, CartesianGrid, ReferenceLine, Tooltip, XAxis, YAxis } from 'recharts'
import type { PricePoint, PriceUpdate } from '../types'
import { fmtPct, fmtPrice, fmtTime } from '../lib/format'
import { useElementSize } from '../hooks/useElementSize'
import { Panel } from './Panel'

interface PriceChartProps {
  ticker: string | null
  data: PricePoint[]
  live?: PriceUpdate
}

export function PriceChart({ ticker, data, live }: PriceChartProps) {
  const [ref, size] = useElementSize<HTMLDivElement>({ width: 600, height: 240 })
  const up = live ? live.price >= live.open_price : true
  const color = up ? '#3fb950' : '#f85149'

  const right = live ? (
    <div className="flex items-baseline gap-3 whitespace-nowrap">
      <span data-testid="chart-price" className="num text-sm font-semibold text-text">{fmtPrice(live.price)}</span>
      <span className={`num text-xs ${up ? 'text-up' : 'text-down'}`}>
        {fmtPct(live.change_percent)}
      </span>
      <span className="num text-[11px] text-muted">open {fmtPrice(live.open_price)}</span>
    </div>
  ) : null

  return (
    <Panel title={ticker ? `${ticker} · Price` : 'Price'} right={right} className="h-full" testId="price-chart">
      <div ref={ref} className="h-full w-full">
        {!ticker ? (
          <Empty text="Select a ticker in the watchlist" />
        ) : data.length < 2 ? (
          <Empty text={`Waiting for ${ticker} prices…`} />
        ) : (
          <AreaChart width={size.width} height={size.height} data={data} margin={{ top: 12, right: 4, bottom: 0, left: 0 }}>
            <defs>
              <linearGradient id="priceFill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={color} stopOpacity={0.35} />
                <stop offset="100%" stopColor={color} stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke="#30363d" strokeDasharray="2 4" vertical={false} />
            <XAxis
              dataKey="t"
              type="number"
              domain={['dataMin', 'dataMax']}
              tickFormatter={fmtTime}
              stroke="#8b949e"
              tick={{ fontSize: 10 }}
              tickLine={false}
              axisLine={{ stroke: '#30363d' }}
              minTickGap={40}
            />
            <YAxis
              orientation="right"
              domain={['auto', 'auto']}
              tickFormatter={(v: number) => v.toFixed(2)}
              stroke="#8b949e"
              tick={{ fontSize: 10 }}
              tickLine={false}
              axisLine={false}
              width={56}
            />
            <Tooltip
              contentStyle={{ background: '#161b22', border: '1px solid #30363d', borderRadius: 4, fontSize: 12 }}
              labelStyle={{ color: '#8b949e' }}
              labelFormatter={(v) => fmtTime(Number(v))}
              formatter={(v) => [fmtPrice(Number(v)), ticker]}
            />
            {live && <ReferenceLine y={live.open_price} stroke="#ecad0a" strokeDasharray="4 4" strokeOpacity={0.6} />}
            <Area
              type="monotone"
              dataKey="p"
              stroke={color}
              strokeWidth={1.75}
              fill="url(#priceFill)"
              isAnimationActive={false}
              dot={false}
            />
          </AreaChart>
        )}
      </div>
    </Panel>
  )
}

function Empty({ text }: { text: string }) {
  return <div className="flex h-full items-center justify-center text-xs text-muted">{text}</div>
}
