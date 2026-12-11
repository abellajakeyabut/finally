import type { ConnectionStatus } from '../types'
import { fmtMoney, fmtSignedMoney, pnlColorClass } from '../lib/format'
import { useFlash } from '../hooks/useFlash'

interface HeaderProps {
  totalValue: number | null
  cash: number | null
  unrealizedPnl: number | null
  status: ConnectionStatus
}

const STATUS_LABEL: Record<ConnectionStatus, string> = {
  connected: 'Live',
  reconnecting: 'Reconnecting',
  disconnected: 'Disconnected',
}

function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col items-end leading-tight">
      <span className="text-[10px] font-medium uppercase tracking-[0.14em] text-muted">{label}</span>
      {children}
    </div>
  )
}

export function Header({ totalValue, cash, unrealizedPnl, status }: HeaderProps) {
  const flash = useFlash(totalValue == null ? null : Math.round(totalValue * 100) / 100)
  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-border bg-panel px-4">
      <div className="flex items-center gap-3">
        <svg width="26" height="26" viewBox="0 0 32 32" aria-hidden>
          <rect width="32" height="32" rx="6" fill="#0d1117" stroke="#30363d" />
          <path d="M5 22l7-8 5 5 10-11" fill="none" stroke="#ecad0a" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <div className="leading-tight">
          <div className="text-lg font-bold tracking-tight">
            Fin<span className="text-accent">Ally</span>
          </div>
          <div className="text-[10px] uppercase tracking-[0.18em] text-muted">AI Trading Workstation</div>
        </div>
      </div>

      <div className="flex items-center gap-7">
        <Stat label="Portfolio value">
          <span data-testid="total-value" className={`price-cell num px-1 text-xl font-semibold text-text ${flash}`}>
            {fmtMoney(totalValue)}
          </span>
        </Stat>
        <Stat label="Unrealized P&L">
          <span data-testid="unrealized-pnl" className={`num text-sm font-medium ${pnlColorClass(unrealizedPnl)}`}>
            {fmtSignedMoney(unrealizedPnl)}
          </span>
        </Stat>
        <Stat label="Cash">
          <span data-testid="cash-balance" className="num text-sm font-medium text-text">
            {fmtMoney(cash)}
          </span>
        </Stat>
        <div className="flex items-center gap-2 rounded-full border border-border bg-bg px-3 py-1" title={`Price stream: ${STATUS_LABEL[status]}`}>
          <span data-testid="connection-status" data-status={status} className="status-dot" aria-label={`Connection ${status}`} />
          <span className="text-[11px] uppercase tracking-wider text-muted">{STATUS_LABEL[status]}</span>
        </div>
      </div>
    </header>
  )
}
