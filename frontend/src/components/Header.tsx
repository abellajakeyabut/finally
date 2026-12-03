import { formatSignedUsd, formatUsd, signClass } from "../lib/format";
import type { ConnectionStatus } from "../lib/types";

const STATUS: Record<ConnectionStatus, { color: string; label: string }> = {
  connected: { color: "bg-up", label: "Live" },
  connecting: { color: "bg-accent", label: "Connecting" },
  reconnecting: { color: "bg-accent", label: "Reconnecting" },
  disconnected: { color: "bg-down", label: "Disconnected" },
};

export function ConnectionDot({ status }: { status: ConnectionStatus }) {
  const s = STATUS[status];
  return (
    <div
      className="flex items-center gap-1.5"
      data-testid="connection-status"
      data-status={status}
      title={`Price stream: ${s.label}`}
    >
      <span className="relative flex h-2.5 w-2.5">
        {status === "connected" && (
          <span className={`absolute inline-flex h-full w-full animate-ping rounded-full opacity-40 ${s.color}`} />
        )}
        <span className={`relative inline-flex h-2.5 w-2.5 rounded-full ${s.color}`} />
      </span>
      <span className="hidden text-[11px] uppercase tracking-wider text-muted md:inline">{s.label}</span>
    </div>
  );
}

function Stat({
  label,
  value,
  valueClass = "text-fg",
  testId,
  className = "",
}: {
  label: string;
  value: string;
  valueClass?: string;
  testId?: string;
  className?: string;
}) {
  return (
    <div className={`flex flex-col leading-tight ${className}`}>
      <span className="text-[10px] uppercase tracking-wider text-faint">{label}</span>
      <span className={`num text-sm font-semibold ${valueClass}`} data-testid={testId}>
        {value}
      </span>
    </div>
  );
}

interface HeaderProps {
  totalValue: number | null;
  cash: number | null;
  pnl: number | null;
  status: ConnectionStatus;
  chatOpen: boolean;
  onToggleChat: () => void;
}

export function Header({ totalValue, cash, pnl, status, chatOpen, onToggleChat }: HeaderProps) {
  return (
    <header className="flex shrink-0 flex-wrap items-center gap-x-6 gap-y-2 border-b border-border bg-panel px-4 py-2">
      <div className="flex items-baseline gap-2">
        <span className="text-lg font-bold tracking-tight text-accent">
          Fin<span className="text-fg">Ally</span>
        </span>
        <span className="hidden text-[10px] uppercase tracking-[0.2em] text-faint sm:inline">
          AI Trading Workstation
        </span>
      </div>
      <div className="ml-auto flex flex-wrap items-center gap-x-6 gap-y-2">
        <Stat label="Portfolio value" value={formatUsd(totalValue)} valueClass="text-accent" testId="total-value" />
        <Stat label="Cash" value={formatUsd(cash)} testId="cash-balance" />
        <Stat
          label="Unrealized P&L"
          value={formatSignedUsd(pnl)}
          valueClass={signClass(pnl)}
          testId="unrealized-pnl"
          className="hidden sm:flex"
        />
        <ConnectionDot status={status} />
        <button
          type="button"
          onClick={onToggleChat}
          aria-pressed={chatOpen}
          className={`rounded-sm border px-2.5 py-1 text-xs font-semibold transition-colors ${
            chatOpen
              ? "border-blue/60 bg-blue/15 text-blue"
              : "border-border text-muted hover:border-blue/60 hover:text-blue"
          }`}
        >
          AI Copilot
        </button>
      </div>
    </header>
  );
}
