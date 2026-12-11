import json

from app import db
from app.llm.prompt import SYSTEM_PROMPT
from app.llm.router import LLM_UNAVAILABLE


def history():
    return db.get_chat_history(100)


# ---------- mock mode ----------

def test_mock_buy_executes_trade(client, mock_mode):
    r = client.post("/api/chat", json={"message": "buy something"})
    assert r.status_code == 200
    body = r.json()
    assert body["message"] == "Mock: buying 1 AAPL."
    assert body["actions"] == {
        "watchlist_changes": [],
        "trades": [{"ticker": "AAPL", "side": "buy", "quantity": 1, "status": "executed", "price": 200.0}],
    }
    assert db.get_position("AAPL")["quantity"] == 1
    assert db.get_cash() == 9800.0


def test_mock_sell_without_shares_fails_gracefully(client, mock_mode):
    r = client.post("/api/chat", json={"message": "sell"})
    assert r.status_code == 200
    t = r.json()["actions"]["trades"][0]
    assert t["status"] == "failed"
    assert "Insufficient shares" in t["error"]
    assert "price" not in t


def test_mock_watch_adds_pypl(client, mock_mode, cache):
    r = client.post("/api/chat", json={"message": "watch pypl"})
    assert r.json()["actions"]["watchlist_changes"] == [{"ticker": "PYPL", "action": "add", "status": "executed"}]
    assert "PYPL" in db.get_watchlist()
    assert "PYPL" in cache
    # second time: already present -> failed, not an error response
    r = client.post("/api/chat", json={"message": "watch pypl"})
    w = r.json()["actions"]["watchlist_changes"][0]
    assert w == {"ticker": "PYPL", "action": "add", "status": "failed", "error": "Already in watchlist"}


def test_mock_plain_reply_and_storage(client, mock_mode):
    r = client.post("/api/chat", json={"message": "hello"})
    assert r.json()["actions"] == {"watchlist_changes": [], "trades": []}
    h = history()
    assert [m["role"] for m in h] == ["user", "assistant"]
    assert h[0]["content"] == "hello" and h[0]["actions"] is None
    assert h[1]["actions"] == {"watchlist_changes": [], "trades": []}


def test_mock_does_not_call_llm(client, mock_mode, monkeypatch):
    def boom(**kw):
        raise AssertionError("LLM called in mock mode")
    monkeypatch.setattr("app.llm.client.completion", boom)
    assert client.post("/api/chat", json={"message": "buy"}).status_code == 200


def test_empty_message_rejected(client, mock_mode):
    r = client.post("/api/chat", json={"message": "   "})
    assert r.status_code == 400
    assert history() == []


# ---------- real mode with patched LiteLLM ----------

def test_real_mode_call_parameters_and_prompt(client, fake_llm):
    client.post("/api/chat", json={"message": "first"})
    r = client.post("/api/chat", json={"message": "how am I doing?"})
    assert r.status_code == 200 and r.json()["message"] == "ok"
    kw = fake_llm.calls[-1]
    assert kw["model"] == "openrouter/openai/gpt-oss-120b"
    assert kw["extra_body"] == {"provider": {"order": ["cerebras"]}}
    assert kw["reasoning_effort"] == "low"
    assert kw["response_format"].__name__ == "LLMResponseFormat"
    msgs = kw["messages"]
    assert msgs[0] == {"role": "system", "content": SYSTEM_PROMPT}
    ctx = msgs[1]["content"]
    assert "Cash: $10,000.00" in ctx and "Total value: $10,000.00" in ctx
    assert "AAPL: $200.00" in ctx  # watchlist with live price
    # prior turn included once, then the new message last
    assert [m["role"] for m in msgs[2:]] == ["user", "assistant", "user"]
    assert msgs[-1] == {"role": "user", "content": "how am I doing?"}


def test_context_includes_positions_with_pnl(client, fake_llm, cache):
    db.execute_trade("NVDA", "buy", 2, 800.0)
    cache.update("NVDA", 880.0)
    client.post("/api/chat", json={"message": "status"})
    ctx = fake_llm.calls[-1]["messages"][1]["content"]
    assert "NVDA: 2 sh @ avg $800.00, now $880.00" in ctx
    assert "P&L $160.00 (+10.00%)" in ctx


def test_history_limited_to_last_20(client, fake_llm):
    for i in range(15):
        client.post("/api/chat", json={"message": f"m{i}"})  # 30 rows stored
    client.post("/api/chat", json={"message": "latest"})
    msgs = fake_llm.calls[-1]["messages"]
    convo = msgs[2:]
    assert len(convo) == 21  # 20 prior + the new one
    assert convo[0]["content"] == "m5"
    assert convo[-1]["content"] == "latest"


def test_assistant_history_includes_action_results(client, fake_llm):
    fake_llm.raw = json.dumps({"message": "buying", "trades": [{"ticker": "AAPL", "side": "buy", "quantity": 1}],
                               "watchlist_changes": []})
    client.post("/api/chat", json={"message": "buy 1 aapl"})
    fake_llm.raw = '{"message": "ok", "trades": [], "watchlist_changes": []}'
    client.post("/api/chat", json={"message": "next"})
    assistant = fake_llm.calls[-1]["messages"][3]
    assert assistant["role"] == "assistant"
    assert assistant["content"].startswith("buying")
    assert '"status":"executed"' in assistant["content"]


def test_watchlist_changes_run_before_trades(client, fake_llm):
    # trade listed first in JSON, but PYPL only gets a price once the add has run
    fake_llm.raw = json.dumps({
        "message": "adding and buying",
        "trades": [{"ticker": "PYPL", "side": "buy", "quantity": 5}],
        "watchlist_changes": [{"ticker": "PYPL", "action": "add"}],
    })
    body = client.post("/api/chat", json={"message": "add pypl and buy 5"}).json()
    assert body["actions"]["watchlist_changes"][0]["status"] == "executed"
    assert body["actions"]["trades"][0] == {"ticker": "PYPL", "side": "buy", "quantity": 5,
                                            "status": "executed", "price": 60.0}
    assert db.get_position("PYPL")["quantity"] == 5


def test_failed_actions_do_not_abort_others(client, fake_llm):
    fake_llm.raw = json.dumps({
        "message": "several things",
        "trades": [
            {"ticker": "TSLA", "side": "sell", "quantity": 100},   # no shares
            {"ticker": "AAPL", "side": "buy", "quantity": 1000},   # insufficient cash
            {"ticker": "ZZZZ", "side": "buy", "quantity": 1},      # no price
            {"ticker": "MSFT", "side": "buy", "quantity": 0},      # bad qty
            {"ticker": "NVDA", "side": "buy", "quantity": 5},      # ok
        ],
        "watchlist_changes": [
            {"ticker": "QQQQ", "action": "add"},     # unknown
            {"ticker": "IBM", "action": "remove"},   # not present
            {"ticker": "GOOGL", "action": "remove"}, # ok
        ],
    })
    r = client.post("/api/chat", json={"message": "do it all"})
    assert r.status_code == 200
    a = r.json()["actions"]
    w = a["watchlist_changes"]
    assert [x["status"] for x in w] == ["failed", "failed", "executed"]
    assert w[0]["error"] == "Unknown ticker"
    assert w[1]["error"] == "Not in watchlist"
    t = a["trades"]
    assert [x["status"] for x in t] == ["failed", "failed", "failed", "failed", "executed"]
    assert "Insufficient shares" in t[0]["error"]
    assert "Insufficient cash" in t[1]["error"]
    assert t[2]["error"] == "No price available for ZZZZ. Add it to the watchlist first."
    assert t[3]["error"] == "Quantity must be greater than 0"
    assert t[4]["price"] == 800.0
    assert "GOOGL" not in db.get_watchlist()
    assert db.get_position("NVDA")["quantity"] == 5
    # stored with the same results
    assert history()[-1]["actions"] == a


def test_malformed_llm_output_returns_502(client, fake_llm):
    fake_llm.raw = "this is not json"
    r = client.post("/api/chat", json={"message": "hi"})
    assert r.status_code == 502
    assert r.json() == {"detail": LLM_UNAVAILABLE}
    h = history()
    assert [m["role"] for m in h] == ["user"]  # user stored, no assistant row


def test_schema_violation_returns_502_and_executes_nothing(client, fake_llm):
    fake_llm.raw = '{"message": "x", "trades": [{"ticker": "AAPL", "side": "short", "quantity": 1}]}'
    r = client.post("/api/chat", json={"message": "hi"})
    assert r.status_code == 502
    assert db.get_positions() == []


def test_llm_exception_returns_502(client, fake_llm):
    fake_llm.error = TimeoutError("timed out")
    r = client.post("/api/chat", json={"message": "hi"})
    assert r.status_code == 502
    assert r.json()["detail"] == "The AI assistant is unavailable right now. Please try again."
    assert [m["role"] for m in history()] == ["user"]


def test_chat_history_endpoint(client, mock_mode):
    client.post("/api/chat", json={"message": "buy"})
    r = client.get("/api/chat/history")
    assert r.status_code == 200
    rows = r.json()
    assert [m["role"] for m in rows] == ["user", "assistant"]
    assert rows[1]["content"] == "Mock: buying 1 AAPL."
    assert rows[1]["actions"]["trades"][0]["status"] == "executed"
    assert {"id", "role", "content", "actions", "created_at"} <= set(rows[0])


def test_chat_history_endpoint_caps_at_50(client, mock_mode):
    for _ in range(30):
        client.post("/api/chat", json={"message": "hello"})
    assert len(client.get("/api/chat/history").json()) == 50
