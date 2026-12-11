import type { LivePosition } from '../lib/portfolio'
import { fmtMoney, fmtPct, fmtPrice, fmtQty, fmtSignedMoney, pnlColorClass } from '../lib/format'
import { Panel } from './Panel'

interface PositionsTableProps {
  positions: LivePosition[]
  onSelect?: (ticker: string) => void
}

export function PositionsTable({ positions, onSelect }: PositionsTableProps) {
  return (
    <Panel
      title="Positions"
      testId="positions-table"
      className="h-full"
      bodyClassName="overflow-auto"
      right={<span className="num text-[11px] text-muted">{positions.length}</span>}
    >
      {positions.length === 0 ? (
        <div className="flex h-full min-h-16 items-center justify-center text-xs text-muted">No positions yet</div>
      ) : (
        <table className="w-full border-collapse text-xs">
          <thead className="sticky top-0 bg-panel text-[10px] uppercase tracking-wider text-muted">
            <tr className="border-b border-border">
              <th className="py-1.5 pl-3 text-left font-medium">Ticker</th>
              <th className="px-2 text-right font-medium">Qty</th>
              <th className="px-2 text-right font-medium">Avg Cost</th>
              <th className="px-2 text-right font-medium">Price</th>
              <th className="px-2 text-right font-medium">Mkt Value</th>
              <th className="px-2 text-right font-medium">Unrl P&amp;L</th>
              <th className="px-2 text-right font-medium">%</th>
              <th className="pl-2 pr-3 text-right font-medium">Weight</th>
            </tr>
          </thead>
          <tbody>
            {positions.map((p) => (
              <tr
                key={p.ticker}
                data-testid={`position-row-${p.ticker}`}
                onClick={() => onSelect?.(p.ticker)}
                className="cursor-pointer border-b border-border/60 hover:bg-panel-2"
              >
                <td className="py-1.5 pl-3 font-semibold text-text">{p.ticker}</td>
                <td data-testid={`position-qty-${p.ticker}`} className="num px-2 text-right">{fmtQty(p.quantity)}</td>
                <td className="num px-2 text-right text-muted">{fmtPrice(p.avg_cost)}</td>
                <td className="num px-2 text-right">{fmtPrice(p.current_price)}</td>
                <td className="num px-2 text-right">{fmtMoney(p.market_value)}</td>
                <td className={`num px-2 text-right ${pnlColorClass(p.unrealized_pnl)}`}>{fmtSignedMoney(p.unrealized_pnl)}</td>
                <td className={`num px-2 text-right ${pnlColorClass(p.unrealized_pnl_percent)}`}>{fmtPct(p.unrealized_pnl_percent)}</td>
                <td className="pl-2 pr-3 text-right">
                  <div className="flex items-center justify-end gap-2">
                    <div className="h-1 w-12 overflow-hidden rounded bg-border">
                      <div className="h-full bg-primary" style={{ width: `${(p.weight * 100).toFixed(1)}%` }} />
                    </div>
                    <span className="num w-10 text-muted">{(p.weight * 100).toFixed(1)}%</span>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  )
}
