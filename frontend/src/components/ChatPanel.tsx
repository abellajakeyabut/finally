import { useEffect, useRef, useState, type FormEvent } from 'react'
import type { ChatActions, ChatMessage, ChatResponse, TradeAction, WatchlistAction } from '../types'
import { fmtPrice, fmtQty } from '../lib/format'

interface ChatPanelProps {
  send: (message: string) => Promise<ChatResponse>
  loadHistory: () => Promise<ChatMessage[]>
  onActions?: (actions: ChatActions) => void
  collapsed: boolean
  onToggle: () => void
}

const GENERIC_ERROR = 'The AI assistant is unavailable right now. Please try again.'

let localId = 0
const nextId = () => `local-${++localId}`

const SUGGESTIONS = ['How is my portfolio doing?', 'Buy 5 NVDA', 'Add PYPL to my watchlist']

export function tradeActionText(a: TradeAction): string {
  const verb = a.side === 'buy' ? 'Buy' : 'Sell'
  if (a.status === 'executed') {
    const past = a.side === 'buy' ? 'Bought' : 'Sold'
    return `${past} ${fmtQty(a.quantity)} ${a.ticker}${a.price != null ? ` @ ${fmtPrice(a.price)}` : ''}`
  }
  return `${verb} ${fmtQty(a.quantity)} ${a.ticker} failed${a.error ? `: ${a.error}` : ''}`
}

export function watchActionText(a: WatchlistAction): string {
  if (a.status === 'executed') return a.action === 'add' ? `Added ${a.ticker} to watchlist` : `Removed ${a.ticker} from watchlist`
  return `${a.action === 'add' ? 'Add' : 'Remove'} ${a.ticker} failed${a.error ? `: ${a.error}` : ''}`
}

function ActionChip({ ok, kind, text }: { ok: boolean; kind: string; text: string }) {
  return (
    <div
      data-testid="chat-action"
      data-status={ok ? 'executed' : 'failed'}
      data-kind={kind}
      className={`flex items-start gap-1.5 rounded border px-2 py-1 text-[11px] ${
        ok ? 'border-up/40 bg-up/10 text-up' : 'border-down/40 bg-down/10 text-down'
      }`}
    >
      <span aria-hidden className="font-bold">{ok ? '✓' : '✗'}</span>
      <span className="num">{text}</span>
    </div>
  )
}

function Actions({ actions }: { actions: ChatActions | null }) {
  if (!actions) return null
  const w = actions.watchlist_changes ?? []
  const t = actions.trades ?? []
  if (w.length === 0 && t.length === 0) return null
  return (
    <div className="mt-1.5 flex flex-col gap-1">
      {w.map((a, i) => (
        <ActionChip key={`w${i}`} kind="watchlist" ok={a.status === 'executed'} text={watchActionText(a)} />
      ))}
      {t.map((a, i) => (
        <ActionChip key={`t${i}`} kind="trade" ok={a.status === 'executed'} text={tradeActionText(a)} />
      ))}
    </div>
  )
}

function Bubble({ msg }: { msg: ChatMessage }) {
  const isUser = msg.role === 'user'
  const isError = msg.role === 'error'
  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div
        data-testid="chat-message"
        data-role={msg.role}
        className={`max-w-[88%] rounded-lg px-3 py-2 text-[13px] leading-snug ${
          isUser
            ? 'rounded-br-sm bg-primary/20 text-text ring-1 ring-primary/40'
            : isError
              ? 'rounded-bl-sm bg-down/10 text-down ring-1 ring-down/40'
              : 'rounded-bl-sm bg-panel-2 text-text ring-1 ring-border'
        }`}
      >
        {!isUser && (
          <div className={`mb-0.5 text-[10px] font-semibold uppercase tracking-wider ${isError ? 'text-down' : 'text-accent'}`}>
            {isError ? 'Error' : 'FinAlly'}
          </div>
        )}
        <div className="whitespace-pre-wrap break-words">{msg.content}</div>
        <Actions actions={msg.actions} />
      </div>
    </div>
  )
}

export function ChatPanel({ send, loadHistory, onActions, collapsed, onToggle }: ChatPanelProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const scrollRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let cancelled = false
    loadHistory()
      .then((hist) => {
        if (cancelled || !Array.isArray(hist)) return
        setMessages((cur) => (cur.length ? cur : hist.map((m) => ({ ...m, actions: m.actions ?? null }))))
      })
      .catch(() => {
        /* history is a nicety; ignore failures */
      })
    return () => {
      cancelled = true
    }
  }, [loadHistory])

  useEffect(() => {
    const el = scrollRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [messages, loading, collapsed])

  const submit = async (text: string) => {
    const message = text.trim()
    if (!message || loading) return
    setInput('')
    setMessages((m) => [...m, { id: nextId(), role: 'user', content: message, actions: null }])
    setLoading(true)
    try {
      const res = await send(message)
      const actions: ChatActions = {
        watchlist_changes: res.actions?.watchlist_changes ?? [],
        trades: res.actions?.trades ?? [],
      }
      setMessages((m) => [...m, { id: nextId(), role: 'assistant', content: res.message, actions }])
      onActions?.(actions)
    } catch (err) {
      const detail = err instanceof Error && err.message ? err.message : GENERIC_ERROR
      setMessages((m) => [...m, { id: nextId(), role: 'error', content: detail, actions: null }])
    } finally {
      setLoading(false)
    }
  }

  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    submit(input)
  }

  if (collapsed) {
    return (
      <aside className="flex h-10 w-full shrink-0 flex-row items-center gap-3 rounded-md border border-border bg-panel px-2 xl:h-auto xl:w-10 xl:flex-col xl:gap-0 xl:px-0 xl:py-2">
        <button
          type="button"
          data-testid="chat-toggle"
          onClick={onToggle}
          aria-label="Open AI assistant"
          title="Open AI assistant"
          className="rounded p-1.5 text-accent hover:bg-panel-2"
        >
          ◀
        </button>
        <span className="text-[11px] font-semibold uppercase tracking-[0.2em] text-muted xl:mt-3 xl:[writing-mode:vertical-rl]">
          AI Assistant
        </span>
      </aside>
    )
  }

  return (
    <aside data-testid="chat-panel" className="flex h-[520px] w-full shrink-0 flex-col rounded-md border border-border bg-panel xl:h-auto xl:w-[360px]">
      <header className="flex h-8 shrink-0 items-center justify-between border-b border-border px-3">
        <h2 className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-muted">
          <span className="h-3 w-0.5 rounded bg-submit" aria-hidden />
          FinAlly AI Assistant
        </h2>
        <button
          type="button"
          data-testid="chat-toggle"
          onClick={onToggle}
          aria-label="Collapse AI assistant"
          title="Collapse"
          className="rounded px-1.5 text-muted hover:bg-panel-2 hover:text-text"
        >
          ▶
        </button>
      </header>

      <div ref={scrollRef} data-testid="chat-messages" className="min-h-0 flex-1 space-y-2.5 overflow-y-auto p-3">
        {messages.length === 0 && !loading && (
          <div className="mt-6 text-center text-xs text-muted">
            <div className="mb-3 text-sm text-text">Ask FinAlly about your portfolio,</div>
            <div className="mb-4">or tell it to trade and manage your watchlist.</div>
            <div className="flex flex-col items-center gap-1.5">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => submit(s)}
                  className="rounded-full border border-border px-3 py-1 text-[11px] text-muted transition hover:border-primary hover:text-primary"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m) => (
          <Bubble key={m.id} msg={m} />
        ))}
        {loading && (
          <div data-testid="chat-loading" role="status" aria-label="FinAlly is thinking" className="flex items-center gap-2 text-xs text-muted">
            <span className="typing rounded-lg bg-panel-2 px-3 py-2 ring-1 ring-border">
              <span />
              <span />
              <span />
            </span>
            Thinking…
          </div>
        )}
      </div>

      <form onSubmit={onSubmit} className="flex shrink-0 gap-2 border-t border-border p-2">
        <input
          data-testid="chat-input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask FinAlly…"
          aria-label="Chat message"
          disabled={loading}
          className="min-w-0 flex-1 rounded border border-border bg-bg px-2.5 py-1.5 text-[13px] text-text placeholder:text-muted/70 focus:border-primary focus:outline-none disabled:opacity-60"
        />
        <button
          data-testid="chat-send"
          type="submit"
          disabled={loading || !input.trim()}
          className="rounded bg-submit px-3 py-1.5 text-xs font-semibold text-white transition hover:brightness-125 disabled:opacity-50"
        >
          Send
        </button>
      </form>
    </aside>
  )
}
