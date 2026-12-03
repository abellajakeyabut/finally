"use client";

import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { formatPrice, formatQuantity } from "../lib/format";
import type { ChatMessage, ChatTradeAction, ChatWatchlistAction } from "../lib/types";

const SUGGESTIONS = [
  "How is my portfolio doing?",
  "Buy 5 shares of NVDA",
  "Add PYPL to my watchlist",
  "What's my biggest risk right now?",
];

const failed = (a: { status?: string; error?: string | null }) => a.status === "failed" || !!a.error;

function TradeChip({ t }: { t: ChatTradeAction }) {
  const bad = failed(t);
  return (
    <li
      data-testid="chat-trade"
      data-status={bad ? "failed" : "executed"}
      className={`rounded-sm border px-2 py-1 text-[11px] ${
        bad ? "border-down/40 bg-down/10 text-down" : "border-up/40 bg-up/10 text-up"
      }`}
    >
      <span className="font-semibold">{bad ? "✗" : "✓"} {t.side.toUpperCase()}</span>{" "}
      <span className="num">
        {formatQuantity(t.quantity)} {t.ticker}
        {!bad && t.price != null && ` @ $${formatPrice(t.price)}`}
      </span>
      {bad && t.error && <span className="text-down/80"> — {t.error}</span>}
    </li>
  );
}

function WatchChip({ w }: { w: ChatWatchlistAction }) {
  const bad = failed(w);
  return (
    <li
      data-testid="chat-watchlist-change"
      data-status={bad ? "failed" : "executed"}
      className={`rounded-sm border px-2 py-1 text-[11px] ${
        bad ? "border-down/40 bg-down/10 text-down" : "border-blue/40 bg-blue/10 text-blue"
      }`}
    >
      <span className="font-semibold">{bad ? "✗" : "✓"}</span> {w.action === "add" ? "Added" : "Removed"}{" "}
      <span className="num font-semibold">{w.ticker}</span> {w.action === "add" ? "to" : "from"} watchlist
      {bad && w.error && <span className="text-down/80"> — {w.error}</span>}
    </li>
  );
}

function Message({ m }: { m: ChatMessage }) {
  const user = m.role === "user";
  const actions = (m.trades?.length ?? 0) + (m.watchlist_changes?.length ?? 0);
  return (
    <div className={`flex flex-col gap-1.5 ${user ? "items-end" : "items-start"}`} data-testid={`chat-${m.role}`}>
      <span className="text-[10px] uppercase tracking-wider text-faint">{user ? "You" : "FinAlly"}</span>
      <div
        className={`max-w-[92%] whitespace-pre-wrap rounded-sm px-3 py-2 text-[13px] leading-relaxed ${
          user
            ? "bg-blue/15 text-fg"
            : m.error
              ? "border border-down/40 bg-down/10 text-down"
              : "border border-border bg-panel-2 text-fg"
        }`}
      >
        {m.content}
      </div>
      {actions > 0 && (
        <ul className="flex max-w-[92%] flex-col gap-1">
          {m.trades?.map((t, i) => <TradeChip key={`t${i}`} t={t} />)}
          {m.watchlist_changes?.map((w, i) => <WatchChip key={`w${i}`} w={w} />)}
        </ul>
      )}
    </div>
  );
}

interface ChatPanelProps {
  messages: ChatMessage[];
  loading: boolean;
  onSend: (text: string) => void;
  onClose: () => void;
}

export function ChatPanel({ messages, loading, onSend, onClose }: ChatPanelProps) {
  const [text, setText] = useState("");
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "end" });
  }, [messages, loading]);

  function send(value = text) {
    const msg = value.trim();
    if (!msg || loading) return;
    onSend(msg);
    setText("");
  }

  function onKey(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  }

  return (
    <aside
      data-testid="chat-panel"
      className="flex min-h-[28rem] flex-col border-border bg-panel lg:min-h-0 lg:w-[22rem] lg:border-l xl:w-96"
    >
      <header className="flex h-10 shrink-0 items-center justify-between border-b border-border px-3">
        <div className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-blue" />
          <h2 className="text-xs font-semibold uppercase tracking-wider text-fg">AI Copilot</h2>
        </div>
        <button type="button" onClick={onClose} aria-label="Close chat" className="px-1 text-faint hover:text-fg">
          ×
        </button>
      </header>

      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-3 py-4" data-testid="chat-messages">
        {messages.length === 0 && (
          <div className="space-y-3">
            <p className="text-[13px] leading-relaxed text-muted">
              I&apos;m <span className="text-accent">FinAlly</span>, your trading copilot. I can analyze your
              portfolio, execute trades and manage your watchlist.
            </p>
            <div className="flex flex-wrap gap-1.5">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => send(s)}
                  className="rounded-sm border border-border px-2 py-1 text-[11px] text-muted hover:border-blue/60 hover:text-blue"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m) => (
          <Message key={m.id} m={m} />
        ))}
        {loading && (
          <div className="flex items-center gap-2 text-[12px] text-muted" data-testid="chat-loading" role="status">
            <span className="flex gap-1">
              <span className="typing-dot h-1.5 w-1.5 rounded-full bg-blue" />
              <span className="typing-dot h-1.5 w-1.5 rounded-full bg-blue" />
              <span className="typing-dot h-1.5 w-1.5 rounded-full bg-blue" />
            </span>
            FinAlly is thinking…
          </div>
        )}
        <div ref={end} />
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
        className="flex shrink-0 items-end gap-2 border-t border-border p-2"
      >
        <textarea
          aria-label="Message FinAlly"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={onKey}
          rows={2}
          placeholder="Ask about your portfolio or tell me to trade…"
          className="min-w-0 flex-1 resize-none rounded-sm border border-border bg-bg px-2 py-1.5 text-[13px] text-fg placeholder:text-faint focus:border-blue focus:outline-none"
        />
        <button
          type="submit"
          disabled={loading || !text.trim()}
          className="rounded-sm bg-purple px-3 py-2 text-xs font-bold text-white hover:bg-purple-hover disabled:opacity-40"
        >
          Send
        </button>
      </form>
    </aside>
  );
}
