import { useEffect, useState } from 'react'
import type { Side, TradeResponse } from '../types'
import { fmtPrice, fmtQty } from '../lib/format'

interface TradeBarProps {
  ticker: string
  onTickerChange: (t: string) => void
  livePrice?: number
  cash: number | null
  onTrade: (ticker: string, quantity: number, side: Side) => Promise<TradeResponse>
}

export function TradeBar({ ticker, onTickerChange, livePrice, cash, onTrade }: TradeBarProps) {
  const [qty, setQty] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState<Side | null>(null)

  useEffect(() => {
    if (!notice) return
    const t = setTimeout(() => setNotice(null), 4000)
    return () => clearTimeout(t)
  }, [notice])

  const submit = async (side: Side) => {
    const t = ticker.trim().toUpperCase()
    const q = Number(qty)
    setError(null)
    setNotice(null)
    if (!t) return setError('Enter a ticker')
    if (!qty.trim() || !Number.isFinite(q) || q <= 0) return setError('Quantity must be greater than 0')
    setBusy(side)
    try {
      const res = await onTrade(t, q, side)
      setNotice(
        `${res.trade.side === 'buy' ? 'Bought' : 'Sold'} ${fmtQty(res.trade.quantity)} ${res.trade.ticker} @ ${fmtPrice(res.trade.price)}`,
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Trade failed')
    } finally {
      setBusy(null)
    }
  }

  const q = Number(qty)
  const estimate = livePrice && Number.isFinite(q) && q > 0 ? livePrice * q : null

  return (
    <section data-testid="trade-bar" className="flex shrink-0 flex-wrap items-center gap-2 rounded-md border border-border bg-panel px-3 py-2">
      <span className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-muted">
        <span className="h-3 w-0.5 rounded bg-accent" aria-hidden />
        Trade
      </span>
      <form
        className="flex flex-wrap items-center gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          submit('buy')
        }}
      >
        <input
          data-testid="trade-ticker"
          aria-label="Ticker"
          placeholder="Ticker"
          value={ticker}
          maxLength={10}
          onChange={(e) => onTickerChange(e.target.value.toUpperCase())}
          className="num w-24 rounded border border-border bg-bg px-2 py-1 text-xs uppercase text-text placeholder:normal-case placeholder:text-muted/70 focus:border-primary focus:outline-none"
        />
        <input
          data-testid="trade-quantity"
          aria-label="Quantity"
          placeholder="Qty"
          type="number"
          min="0"
          step="any"
          inputMode="decimal"
          value={qty}
          onChange={(e) => setQty(e.target.value)}
          className="num w-24 rounded border border-border bg-bg px-2 py-1 text-xs text-text placeholder:text-muted/70 focus:border-primary focus:outline-none"
        />
        <button
          type="button"
          data-testid="trade-buy"
          disabled={busy !== null}
          onClick={() => submit('buy')}
          className="rounded bg-up/90 px-4 py-1 text-xs font-bold uppercase tracking-wider text-bg transition hover:bg-up disabled:opacity-50"
        >
          {busy === 'buy' ? '…' : 'Buy'}
        </button>
        <button
          type="button"
          data-testid="trade-sell"
          disabled={busy !== null}
          onClick={() => submit('sell')}
          className="rounded bg-down/90 px-4 py-1 text-xs font-bold uppercase tracking-wider text-bg transition hover:bg-down disabled:opacity-50"
        >
          {busy === 'sell' ? '…' : 'Sell'}
        </button>
      </form>
      <div className="num ml-1 text-[11px] text-muted">
        {livePrice != null && <span>Mkt {fmtPrice(livePrice)}</span>}
        {estimate != null && (
          <span className={estimate > (cash ?? Infinity) ? 'text-down' : ''}> · Est. ${fmtPrice(estimate)}</span>
        )}
      </div>
      <div className="ml-auto text-xs">
        {error && (
          <span data-testid="trade-error" role="alert" className="text-down">
            {error}
          </span>
        )}
        {notice && !error && (
          <span data-testid="trade-success" className="text-up">
            {notice}
          </span>
        )}
      </div>
    </section>
  )
}
