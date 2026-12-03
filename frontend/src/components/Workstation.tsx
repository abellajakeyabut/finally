"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../lib/api";
import { formatPrice, formatQuantity } from "../lib/format";
import { computeLivePortfolio } from "../lib/portfolio";
import type { ChatMessage, Portfolio, Snapshot, TradeRequest } from "../lib/types";
import { usePriceStream } from "../lib/usePriceStream";
import { ChatPanel } from "./ChatPanel";
import { PnlChart, PriceChart } from "./charts";
import { Header } from "./Header";
import { Heatmap } from "./Heatmap";
import { PositionsTable } from "./PositionsTable";
import { TradeBar } from "./TradeBar";
import { Watchlist } from "./Watchlist";

const TICKER_RE = /^[A-Z]{1,5}(\.[A-Z]{1,2})?$/;
const REFRESH_MS = 30_000;

let nextId = 0;
const msgId = () => `m${Date.now()}-${nextId++}`;

export function Workstation() {
  const { status, quotes, history } = usePriceStream();

  // null = endpoint unavailable (falls back to whatever the stream carries)
  const [watchlist, setWatchlist] = useState<string[] | null>(null);
  const [watchlistError, setWatchlistError] = useState<string | null>(null);
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [portfolioError, setPortfolioError] = useState<string | null>(null);
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [historyError, setHistoryError] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [chatOpen, setChatOpen] = useState(true);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [chatLoading, setChatLoading] = useState(false);

  const refreshWatchlist = useCallback(async () => {
    try {
      setWatchlist(await api.getWatchlist());
      setWatchlistError(null);
    } catch (e) {
      setWatchlistError((e as Error).message);
    }
  }, []);

  const refreshPortfolio = useCallback(async () => {
    try {
      setPortfolio(await api.getPortfolio());
      setPortfolioError(null);
    } catch (e) {
      setPortfolioError((e as Error).message);
    }
  }, []);

  const refreshHistory = useCallback(async () => {
    try {
      setSnapshots(await api.getHistory());
      setHistoryError(false);
    } catch {
      setHistoryError(true);
    }
  }, []);

  const refreshAll = useCallback(
    () => Promise.all([refreshWatchlist(), refreshPortfolio(), refreshHistory()]),
    [refreshWatchlist, refreshPortfolio, refreshHistory],
  );

  useEffect(() => {
    refreshAll();
    const t = setInterval(refreshAll, REFRESH_MS);
    return () => clearInterval(t);
  }, [refreshAll]);

  // Stream order is stable (the cache's insertion order), so the fallback list doesn't jump.
  const streamTickers = useMemo(() => Object.keys(quotes), [quotes]);
  const tickers = watchlist ?? streamTickers;
  const activeTicker = selected ?? tickers[0] ?? null;

  const live = useMemo(() => (portfolio ? computeLivePortfolio(portfolio, quotes) : null), [portfolio, quotes]);

  // Keep a ref to the latest quotes so callbacks don't re-create every tick.
  const quotesRef = useRef(quotes);
  quotesRef.current = quotes;
  const priceOf = useCallback((t: string) => quotesRef.current[t]?.price, []);

  const handleTrade = useCallback(
    async (req: TradeRequest) => {
      const result = await api.trade(req);
      await refreshAll();
      const price = result?.price ?? quotesRef.current[req.ticker]?.price;
      const verb = req.side === "buy" ? "Bought" : "Sold";
      return `${verb} ${formatQuantity(req.quantity)} ${req.ticker}${price != null ? ` @ $${formatPrice(price)}` : ""}`;
    },
    [refreshAll],
  );

  const handleAdd = useCallback(
    async (ticker: string) => {
      if (!TICKER_RE.test(ticker)) throw new Error(`"${ticker}" is not a valid ticker symbol`);
      if (tickers.includes(ticker)) throw new Error(`${ticker} is already on the watchlist`);
      await api.addTicker(ticker);
      await refreshWatchlist();
      setSelected(ticker);
    },
    [tickers, refreshWatchlist],
  );

  const handleRemove = useCallback(
    async (ticker: string) => {
      await api.removeTicker(ticker);
      await refreshWatchlist();
      if (selected === ticker) setSelected(null);
    },
    [selected, refreshWatchlist],
  );

  const handleChat = useCallback(
    async (text: string) => {
      setMessages((m) => [...m, { id: msgId(), role: "user", content: text }]);
      setChatLoading(true);
      try {
        const res = await api.chat(text);
        setMessages((m) => [
          ...m,
          {
            id: msgId(),
            role: "assistant",
            content: res?.message ?? "",
            trades: res?.trades ?? [],
            watchlist_changes: res?.watchlist_changes ?? [],
          },
        ]);
        if (res?.trades?.length || res?.watchlist_changes?.length) await refreshAll();
      } catch (e) {
        setMessages((m) => [
          ...m,
          {
            id: msgId(),
            role: "assistant",
            content: `Sorry, I couldn't process that (${(e as Error).message}). Please try again.`,
            error: true,
          },
        ]);
      } finally {
        setChatLoading(false);
      }
    },
    [refreshAll],
  );

  return (
    <div className="flex min-h-screen flex-col lg:h-screen">
      <Header
        totalValue={live?.totalValue ?? null}
        cash={live?.cash ?? null}
        pnl={live?.pnl ?? null}
        status={status}
        chatOpen={chatOpen}
        onToggleChat={() => setChatOpen((o) => !o)}
      />

      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-2 p-2 lg:flex-row">
          <div className="h-[26rem] shrink-0 lg:h-auto lg:w-[21rem]">
            <Watchlist
              tickers={tickers}
              quotes={quotes}
              history={history}
              selected={activeTicker}
              onSelect={setSelected}
              onAdd={handleAdd}
              onRemove={handleRemove}
              notice={watchlist === null && watchlistError ? "Watchlist API unavailable: showing streamed tickers" : null}
            />
          </div>

          <main className="flex min-h-0 min-w-0 flex-1 flex-col gap-2 lg:overflow-y-auto">
            <div className="h-72 shrink-0 lg:h-[40%] lg:min-h-64">
              <PriceChart
                ticker={activeTicker}
                quote={activeTicker ? quotes[activeTicker] : undefined}
                points={activeTicker ? history[activeTicker] : undefined}
              />
            </div>
            <TradeBar selected={activeTicker} priceOf={priceOf} onTrade={handleTrade} />
            <div className="grid shrink-0 grid-cols-1 gap-2 xl:grid-cols-2">
              <div className="h-64">
                <Heatmap positions={live?.positions ?? []} onSelect={setSelected} />
              </div>
              <div className="h-64">
                <PnlChart snapshots={snapshots} liveValue={live?.totalValue ?? null} unavailable={historyError} />
              </div>
            </div>
            <PositionsTable positions={live?.positions ?? []} onSelect={setSelected} error={portfolioError} />
          </main>
        </div>

        {chatOpen && (
          <ChatPanel
            messages={messages}
            loading={chatLoading}
            onSend={handleChat}
            onClose={() => setChatOpen(false)}
          />
        )}
      </div>
    </div>
  );
}
