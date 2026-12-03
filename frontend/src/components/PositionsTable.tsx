import { formatPercent, formatPrice, formatQuantity, formatSignedUsd, formatUsd, signClass } from "../lib/format";
import type { LivePosition } from "../lib/portfolio";
import { EmptyState, Panel } from "./Panel";

const COLS = ["Ticker", "Qty", "Avg cost", "Price", "Mkt value", "Unrealized P&L", "% chg"];

export function PositionsTable({
  positions,
  onSelect,
  error,
}: {
  positions: LivePosition[];
  onSelect?: (ticker: string) => void;
  error?: string | null;
}) {
  return (
    <Panel
      title="Positions"
      testId="positions"
      right={<span className="num text-[11px] text-faint">{positions.length}</span>}
      bodyClassName="overflow-x-auto"
    >
      {positions.length === 0 ? (
        <EmptyState>{error ? `Portfolio unavailable: ${error}` : "No open positions"}</EmptyState>
      ) : (
        <table className="w-full min-w-[560px] text-xs">
          <thead>
            <tr className="text-[10px] uppercase tracking-wider text-faint">
              {COLS.map((c, i) => (
                <th key={c} className={`px-3 py-1.5 font-medium ${i === 0 ? "text-left" : "text-right"}`}>
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {positions.map((p) => (
              <tr
                key={p.ticker}
                data-testid={`position-row-${p.ticker}`}
                onClick={() => onSelect?.(p.ticker)}
                className="cursor-pointer border-t border-border/60 hover:bg-panel-2"
              >
                <td className="px-3 py-1.5 font-semibold text-fg">{p.ticker}</td>
                <td className="num px-3 py-1.5 text-right">{formatQuantity(p.quantity)}</td>
                <td className="num px-3 py-1.5 text-right">{formatPrice(p.avgCost)}</td>
                <td className="num px-3 py-1.5 text-right">{formatPrice(p.price)}</td>
                <td className="num px-3 py-1.5 text-right">{formatUsd(p.marketValue)}</td>
                <td className={`num px-3 py-1.5 text-right ${signClass(p.pnl)}`}>{formatSignedUsd(p.pnl)}</td>
                <td className={`num px-3 py-1.5 text-right ${signClass(p.pnlPercent)}`}>
                  {formatPercent(p.pnlPercent)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  );
}
