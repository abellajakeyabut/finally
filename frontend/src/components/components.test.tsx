import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { LivePosition } from "../lib/portfolio";
import { ChatPanel } from "./ChatPanel";
import { ConnectionDot } from "./Header";
import { Heatmap, heatColor } from "./Heatmap";
import { PositionsTable } from "./PositionsTable";
import { TradeBar } from "./TradeBar";
import { FLASH_MS, FlashPrice, Watchlist } from "./Watchlist";

const pos = (ticker: string, pnl: number, value = 1000): LivePosition => ({
  ticker,
  quantity: 10,
  avgCost: (value - pnl) / 10,
  price: value / 10,
  marketValue: value,
  costBasis: value - pnl,
  pnl,
  pnlPercent: (pnl / (value - pnl)) * 100,
  weight: 0.5,
});

describe("FlashPrice", () => {
  it("flashes up then down, and clears after the hold time", () => {
    vi.useFakeTimers();
    const { rerender } = render(<FlashPrice price={100} />);
    const el = screen.getByTestId("flash-price");
    expect(el).not.toHaveClass("flash-up");

    rerender(<FlashPrice price={101} />);
    expect(el).toHaveClass("flash-up");
    expect(el).toHaveTextContent("101.00");
    act(() => vi.advanceTimersByTime(FLASH_MS + 1));
    expect(el).not.toHaveClass("flash-up");

    rerender(<FlashPrice price={99.5} />);
    expect(el).toHaveClass("flash-down");
    vi.useRealTimers();
  });

  it("does not flash when the price is unchanged", () => {
    const { rerender } = render(<FlashPrice price={100} />);
    rerender(<FlashPrice price={100} />);
    expect(screen.getByTestId("flash-price").className).not.toMatch(/flash-(up|down)/);
  });
});

describe("Watchlist", () => {
  const base = {
    tickers: ["AAPL", "MSFT"],
    quotes: {},
    history: {},
    selected: "AAPL",
    onSelect: vi.fn(),
    onRemove: vi.fn().mockResolvedValue(undefined),
  };

  it("adds a ticker in upper case", async () => {
    const onAdd = vi.fn().mockResolvedValue(undefined);
    render(<Watchlist {...base} onAdd={onAdd} />);
    fireEvent.change(screen.getByLabelText("Ticker to add"), { target: { value: " pypl " } });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Add" })));
    expect(onAdd).toHaveBeenCalledWith("PYPL");
  });

  it("shows the error when adding fails", async () => {
    const onAdd = vi.fn().mockRejectedValue(new Error("Unknown ticker"));
    render(<Watchlist {...base} onAdd={onAdd} />);
    fireEvent.change(screen.getByLabelText("Ticker to add"), { target: { value: "ZZZZ" } });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Add" })));
    expect(screen.getByRole("alert")).toHaveTextContent("Unknown ticker");
  });

  it("removes without selecting the row", async () => {
    const onSelect = vi.fn();
    const onRemove = vi.fn().mockResolvedValue(undefined);
    render(<Watchlist {...base} onSelect={onSelect} onRemove={onRemove} onAdd={vi.fn()} />);
    await act(async () => fireEvent.click(screen.getByLabelText("Remove MSFT")));
    expect(onRemove).toHaveBeenCalledWith("MSFT");
    expect(onSelect).not.toHaveBeenCalled();
    fireEvent.click(screen.getByTestId("watchlist-row-MSFT"));
    expect(onSelect).toHaveBeenCalledWith("MSFT");
  });
});

describe("ConnectionDot", () => {
  it("exposes the status for styling and tests", () => {
    render(<ConnectionDot status="reconnecting" />);
    expect(screen.getByTestId("connection-status")).toHaveAttribute("data-status", "reconnecting");
  });
});

describe("TradeBar", () => {
  it("submits a buy for the selected ticker and shows the result", async () => {
    const onTrade = vi.fn().mockResolvedValue("Bought 3 AAPL @ $190.00");
    render(<TradeBar selected="AAPL" priceOf={() => 190} onTrade={onTrade} />);
    fireEvent.change(screen.getByLabelText("Quantity"), { target: { value: "3" } });
    expect(screen.getByText(/570\.00/)).toBeInTheDocument();
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Buy" })));
    expect(onTrade).toHaveBeenCalledWith({ ticker: "AAPL", quantity: 3, side: "buy" });
    expect(screen.getByTestId("trade-result")).toHaveTextContent("Bought 3 AAPL");
  });

  it("shows server errors and blocks invalid quantities", async () => {
    const onTrade = vi.fn().mockRejectedValue(new Error("Insufficient shares"));
    render(<TradeBar selected="AAPL" priceOf={() => 190} onTrade={onTrade} />);
    expect(screen.getByRole("button", { name: "Sell" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Quantity"), { target: { value: "1" } });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Sell" })));
    expect(screen.getByTestId("trade-result")).toHaveTextContent("Insufficient shares");
  });
});

describe("Heatmap and positions", () => {
  it("colours profit and loss cells", () => {
    render(<Heatmap positions={[pos("AAPL", 100), pos("TSLA", -50)]} />);
    expect(screen.getByTestId("heatmap-cell-AAPL")).toHaveClass("pnl-positive");
    expect(screen.getByTestId("heatmap-cell-TSLA")).toHaveClass("pnl-negative");
    expect(heatColor(10)).toBe("rgb(35, 154, 62)");
    expect(heatColor(-10)).toBe("rgb(218, 54, 51)");
    expect(heatColor(0)).toBe("rgb(45, 51, 59)");
  });

  it("shows empty states", () => {
    render(<Heatmap positions={[]} />);
    expect(screen.getByText(/No positions yet/)).toBeInTheDocument();
    render(<PositionsTable positions={[]} />);
    expect(screen.getByText("No open positions")).toBeInTheDocument();
  });

  it("renders a positions row", () => {
    render(<PositionsTable positions={[pos("AAPL", 100)]} />);
    const row = screen.getByTestId("position-row-AAPL");
    expect(within(row).getByText("+$100.00")).toHaveClass("text-up");
  });
});

describe("ChatPanel", () => {
  it("renders messages with inline trade and watchlist confirmations", () => {
    render(
      <ChatPanel
        loading={false}
        onSend={vi.fn()}
        onClose={vi.fn()}
        messages={[
          { id: "1", role: "user", content: "buy apple" },
          {
            id: "2",
            role: "assistant",
            content: "Done.",
            trades: [
              { ticker: "AAPL", side: "buy", quantity: 1, status: "executed", price: 190 },
              { ticker: "TSLA", side: "buy", quantity: 999, status: "failed", error: "Insufficient cash" },
            ],
            watchlist_changes: [{ ticker: "PYPL", action: "add", status: "executed" }],
          },
        ]}
      />,
    );
    const trades = screen.getAllByTestId("chat-trade");
    expect(trades[0]).toHaveAttribute("data-status", "executed");
    expect(trades[0]).toHaveTextContent("BUY 1 AAPL @ $190.00");
    expect(trades[1]).toHaveAttribute("data-status", "failed");
    expect(trades[1]).toHaveTextContent("Insufficient cash");
    expect(screen.getByTestId("chat-watchlist-change")).toHaveTextContent("Added PYPL to watchlist");
  });

  it("shows a loading indicator while waiting", () => {
    render(<ChatPanel loading={true} onSend={vi.fn()} onClose={vi.fn()} messages={[]} />);
    expect(screen.getByTestId("chat-loading")).toBeInTheDocument();
  });

  it("sends on Enter and clears the input", () => {
    const onSend = vi.fn();
    render(<ChatPanel loading={false} onSend={onSend} onClose={vi.fn()} messages={[]} />);
    const box = screen.getByLabelText("Message FinAlly");
    fireEvent.change(box, { target: { value: "hello" } });
    fireEvent.keyDown(box, { key: "Enter" });
    expect(onSend).toHaveBeenCalledWith("hello");
    expect(box).toHaveValue("");
  });
});
