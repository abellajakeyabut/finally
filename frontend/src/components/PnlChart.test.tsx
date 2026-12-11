import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { PnlChart, buildPnlSeries } from './PnlChart'

describe('PnlChart', () => {
  it('builds a series from snapshots plus the live total', () => {
    const series = buildPnlSeries(
      [
        { total_value: 10000, recorded_at: '2026-01-01T00:00:00Z' },
        { total_value: 10050, recorded_at: '2026-01-01T00:00:30Z' },
      ],
      10100,
      Date.parse('2026-01-01T00:01:00Z'),
    )
    expect(series.map((p) => p.v)).toEqual([10000, 10050, 10100])
  })

  it('renders the chart container with data', () => {
    const { container } = render(
      <PnlChart snapshots={[{ total_value: 10000, recorded_at: '2026-01-01T00:00:00Z' }]} liveTotal={10000} />,
    )
    expect(screen.getByTestId('pnl-chart')).toBeInTheDocument()
    expect(container.querySelector('.recharts-surface')).not.toBeNull()
  })
})
