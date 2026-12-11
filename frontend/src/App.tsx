import { useCallback, useEffect, useMemo, useState } from 'react'
import type { Portfolio, Side, Snapshot, WatchlistEntry } from './types'
import { api } from './lib/api'
import { computeLivePortfolio } from './lib/portfolio'
import { usePriceStream } from './hooks/usePriceStream'
import { Header } from './components/Header'
import { Watchlist } from './components/Watchlist'
import { PriceChart } from './components/PriceChart'
import { Heatmap } from './components/Heatmap'
import { PnlChart } from './components/PnlChart'
import { PositionsTable } from './components/PositionsTable'
import { TradeBar } from './components/TradeBar'
import { ChatPanel } from './components/ChatPanel'

const HISTORY_REFRESH_MS = 30_000

export default function App() {
  const { prices, history, status } = usePriceStream()
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null)
  const [snapshots, setSnapshots] = useState<Snapshot[]>([])
  const [watchlist, setWatchlist] = useState<WatchlistEntry[]>([])
  const [selected, setSelected] = useState<string | null>(null)
  const [tradeTicker, setTradeTicker] = useState('')
  const [chatCollapsed, setChatCollapsed] = useState(false)

  const refreshPortfolio = useCallback(() => api.getPortfolio().then(setPortfolio).catch(() => {}), [])
  const refreshHistory = useCallback(() => api.getHistory().then(setSnapshots).catch(() => {}), [])
  const refreshWatchlist = useCallback(() => api.getWatchlist().then(setWatchlist).catch(() => {}), [])

  useEffect(() => {
    refreshPortfolio()
    refreshHistory()
    refreshWatchlist()
    const id = setInterval(refreshHistory, HISTORY_REFRESH_MS)
    return () => clearInterval(id)
  }, [refreshPortfolio, refreshHistory, refreshWatchlist])

  // Default the selection to the first watchlist ticker.
  useEffect(() => {
    if (!selected && watchlist.length > 0) setSelected(watchlist[0].ticker)
  }, [selected, watchlist])

  const live = useMemo(() => computeLivePortfolio(portfolio, prices), [portfolio, prices])

  const select = useCallback((t: string) => {
    setSelected(t)
    setTradeTicker(t)
  }, [])

  const addWatch = useCallback(
    async (ticker: string) => {
      const entry = await api.addWatch(ticker)
      setWatchlist((w) => (w.some((e) => e.ticker === entry.ticker) ? w : [...w, entry]))
    },
    [],
  )

  const removeWatch = useCallback(
    async (ticker: string) => {
      await api.removeWatch(ticker)
      setWatchlist((w) => w.filter((e) => e.ticker !== ticker))
      setSelected((s) => (s === ticker ? null : s))
    },
    [],
  )

  const trade = useCallback(
    async (ticker: string, quantity: number, side: Side) => {
      const res = await api.trade(ticker, quantity, side)
      setPortfolio((p) => (p ? { ...p, cash_balance: res.cash_balance } : p))
      await Promise.all([refreshPortfolio(), refreshHistory()])
      return res
    },
    [refreshPortfolio, refreshHistory],
  )

  const onChatActions = useCallback(() => {
    refreshPortfolio()
    refreshHistory()
    refreshWatchlist()
  }, [refreshPortfolio, refreshHistory, refreshWatchlist])

  return (
    <div className="flex h-full flex-col bg-bg text-text">
      <Header
        totalValue={live?.totalValue ?? null}
        cash={live?.cash ?? null}
        unrealizedPnl={live?.unrealizedPnl ?? null}
        status={status}
      />
      <main className="flex min-h-0 flex-1 flex-col gap-2 overflow-auto p-2 xl:flex-row xl:overflow-hidden">
        <div className="h-[420px] shrink-0 xl:h-auto xl:w-[340px]">
          <Watchlist
            entries={watchlist}
            prices={prices}
            history={history}
            selected={selected}
            onSelect={select}
            onAdd={addWatch}
            onRemove={removeWatch}
          />
        </div>

        <div className="flex shrink-0 min-w-0 flex-col gap-2 xl:min-h-0 xl:flex-1 xl:shrink">
          <div className="h-[280px] shrink-0 xl:h-auto xl:min-h-[200px] xl:flex-[1.3]">
            <PriceChart ticker={selected} data={selected ? history[selected] ?? [] : []} live={selected ? prices[selected] : undefined} />
          </div>
          <div className="grid shrink-0 grid-cols-1 gap-2 md:grid-cols-2 xl:min-h-[180px] xl:flex-1 xl:shrink">
            <div className="h-[220px] xl:h-auto">
              <Heatmap positions={live?.positions ?? []} onSelect={select} />
            </div>
            <div className="h-[220px] xl:h-auto">
              <PnlChart snapshots={snapshots} liveTotal={live?.totalValue ?? null} />
            </div>
          </div>
          <div className="h-[200px] shrink-0 xl:h-auto xl:min-h-[120px] xl:flex-1 xl:shrink">
            <PositionsTable positions={live?.positions ?? []} onSelect={select} />
          </div>
          <TradeBar
            ticker={tradeTicker}
            onTickerChange={setTradeTicker}
            livePrice={prices[tradeTicker.trim().toUpperCase()]?.price}
            cash={live?.cash ?? null}
            onTrade={trade}
          />
        </div>

        <ChatPanel
          send={api.chat}
          loadHistory={api.getChatHistory}
          onActions={onChatActions}
          collapsed={chatCollapsed}
          onToggle={() => setChatCollapsed((c) => !c)}
        />
      </main>
    </div>
  )
}
