import { Line, LineChart, YAxis } from 'recharts'
import type { PricePoint } from '../types'

interface SparklineProps {
  data: PricePoint[]
  width?: number
  height?: number
}

export function Sparkline({ data, width = 84, height = 26 }: SparklineProps) {
  if (data.length < 2) {
    return <div style={{ width, height }} className="flex items-center"><div className="h-px w-full bg-border" /></div>
  }
  const up = data[data.length - 1].p >= data[0].p
  return (
    <LineChart width={width} height={height} data={data} margin={{ top: 2, right: 0, bottom: 2, left: 0 }}>
      <YAxis hide domain={['dataMin', 'dataMax']} />
      <Line
        type="monotone"
        dataKey="p"
        stroke={up ? '#3fb950' : '#f85149'}
        strokeWidth={1.25}
        dot={false}
        isAnimationActive={false}
      />
    </LineChart>
  )
}
