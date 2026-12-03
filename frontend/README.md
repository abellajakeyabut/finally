# FinAlly frontend

Next.js (App Router, TypeScript, Tailwind v4) built as a static export and served
by FastAPI on the same origin. Charts use TradingView Lightweight Charts (canvas).
The heatmap is a small squarified treemap (`src/lib/treemap.ts`).

```bash
npm install
npm run dev        # http://localhost:3000, proxies /api/* to FastAPI on :8000 (BACKEND_URL to override)
npm test           # Vitest + React Testing Library
npm run typecheck
npm run build      # static export -> out/
```

After `npm run build`, the backend serves `frontend/out` automatically
(`uv run uvicorn app.main:app` from `backend/`, then open http://localhost:8000).
In Docker, copy `out/` to `backend/static/`, or set `STATIC_DIR`.

The response shapes this UI expects are in `../planning/FRONTEND_API_CONTRACT.md`.

## Layout

| Path | What |
|---|---|
| `src/components/Workstation.tsx` | Page state: SSE, REST data, handlers, layout |
| `src/lib/usePriceStream.ts` | `EventSource` hook: quotes + per-ticker history since page load, connection status |
| `src/lib/portfolio.ts` | Live valuation of positions from streamed prices |
| `src/lib/api.ts` | REST client; surfaces `{"detail": ...}` errors |
| `src/components/*` | Header, Watchlist (flash + sparklines), charts, Heatmap, PositionsTable, TradeBar, ChatPanel |
