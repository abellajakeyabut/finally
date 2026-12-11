import { useState, type FormEvent } from 'react'
import type { PricePoint, PriceUpdate, WatchlistEntry } from '../types'
import { fmtPct, fmtPrice } from '../lib/format'
import { useFlash } from '../hooks/useFlash'
import { Panel } from './Panel'
import { Sparkline } from './Sparkline'

interface WatchlistProps {
  entries: WatchlistEntry[]
  prices: Record<string, PriceUpdate>
  history: Record<string, PricePoint[]>
  selected: string | null
  onSelect: (ticker: string) => void
  onAdd: (ticker: string) => Promise<void>
  onRemove: (ticker: string) => Promise<void>
}

interface RowProps {
  entry: WatchlistEntry
  live?: PriceUpdate
  history: PricePoint[]
  selected: boolean
  onSelect: () => void
  onRemove: () => void
}

export function WatchlistRow({ entry, live, history, selected, onSelect, onRemove }: RowProps) {
  const t = entry.ticker
  const price = live?.price ?? entry.price
  const change = live?.change_percent ?? entry.change_percent
  const flash = useFlash(price)
  return (
    <tr
      data-testid={`watchlist-row-${t}`}
      onClick={onSelect}
      aria-selected={selected}
      className={`group cursor-pointer border-b border-border/60 transition-colors hover:bg-panel-2 ${
        selected ? 'bg-panel-2 shadow-[inset_2px_0_0_#ecad0a]' : ''
      }`}
    >
      <td className="py-1.5 pl-3 pr-1">
        <div className="text-[13px] font-semibold tracking-wide text-text">{t}</div>
      </td>
      <td className="px-1 py-1">
        <Sparkline data={history} />
      </td>
      <td className="px-1 py-1.5 text-right">
        <span data-testid={`price-${t}`} className={`price-cell num inline-block px-1 text-[13px] text-text ${flash}`}>
          {fmtPrice(price)}
        </span>
      </td>
      <td className="py-1.5 pl-1 pr-1 text-right">
        <span
          data-testid={`change-${t}`}
          className={`num text-xs ${change == null || change === 0 ? 'text-muted' : change > 0 ? 'text-up' : 'text-down'}`}
        >
          {fmtPct(change)}
        </span>
      </td>
      <td className="w-6 py-1.5 pr-2 text-right">
        <button
          type="button"
          data-testid={`watchlist-remove-${t}`}
          aria-label={`Remove ${t} from watchlist`}
          title={`Remove ${t}`}
          onClick={(e) => {
            e.stopPropagation()
            onRemove()
          }}
          className="rounded px-1 text-muted opacity-40 transition hover:bg-down/20 hover:text-down group-hover:opacity-100"
        >
          ×
        </button>
      </td>
    </tr>
  )
}

export function Watchlist({ entries, prices, history, selected, onSelect, onAdd, onRemove }: WatchlistProps) {
  const [input, setInput] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const ticker = input.trim().toUpperCase()
    if (!ticker) return
    setBusy(true)
    setError(null)
    try {
      await onAdd(ticker)
      setInput('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add ticker')
    } finally {
      setBusy(false)
    }
  }

  const remove = async (ticker: string) => {
    setError(null)
    try {
      await onRemove(ticker)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not remove ticker')
    }
  }

  return (
    <Panel
      title="Watchlist"
      right={<span className="num text-[11px] text-muted">{entries.length}</span>}
      className="h-full"
      bodyClassName="flex flex-col"
    >
      <form onSubmit={submit} className="flex gap-1.5 border-b border-border p-2">
        <input
          data-testid="watchlist-add-input"
          value={input}
          onChange={(e) => setInput(e.target.value.toUpperCase())}
          placeholder="Add ticker…"
          maxLength={10}
          aria-label="Ticker to add"
          className="num min-w-0 flex-1 rounded border border-border bg-bg px-2 py-1 text-xs uppercase text-text placeholder:normal-case placeholder:text-muted/70 focus:border-primary focus:outline-none"
        />
        <button
          data-testid="watchlist-add-button"
          type="submit"
          disabled={busy}
          className="rounded bg-primary px-2.5 py-1 text-xs font-semibold text-white transition hover:brightness-110 disabled:opacity-50"
        >
          Add
        </button>
      </form>
      {error && (
        <div data-testid="watchlist-error" role="alert" className="border-b border-border bg-down/10 px-3 py-1 text-xs text-down">
          {error}
        </div>
      )}
      <div className="min-h-0 flex-1 overflow-y-auto">
        {entries.length === 0 ? (
          <div className="p-4 text-center text-xs text-muted">Watchlist is empty. Add a ticker above.</div>
        ) : (
          <table className="w-full border-collapse">
            <thead className="sticky top-0 z-10 bg-panel text-[10px] uppercase tracking-wider text-muted">
              <tr className="border-b border-border">
                <th className="py-1 pl-3 text-left font-medium">Sym</th>
                <th className="px-1 py-1 text-left font-medium">Trend</th>
                <th className="px-1 py-1 text-right font-medium">Last</th>
                <th className="px-1 py-1 text-right font-medium">Chg</th>
                <th aria-label="Remove" />
              </tr>
            </thead>
            <tbody>
              {entries.map((entry) => (
                <WatchlistRow
                  key={entry.ticker}
                  entry={entry}
                  live={prices[entry.ticker]}
                  history={history[entry.ticker] ?? []}
                  selected={selected === entry.ticker}
                  onSelect={() => onSelect(entry.ticker)}
                  onRemove={() => remove(entry.ticker)}
                />
              ))}
            </tbody>
          </table>
        )}
      </div>
    </Panel>
  )
}
