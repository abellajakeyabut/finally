import pytest

from app.llm.client import LLMError, mock_response, parse_response
from app.llm.schema import ChatResponse, LLMResponseFormat


def test_full_response_parses():
    r = parse_response(
        '{"message": "hi", "trades": [{"ticker": " nvda ", "side": "BUY", "quantity": 2.5}],'
        ' "watchlist_changes": [{"ticker": "pypl", "action": "Add"}]}'
    )
    assert r.message == "hi"
    assert r.trades[0].ticker == "NVDA" and r.trades[0].side == "buy" and r.trades[0].quantity == 2.5
    assert r.watchlist_changes[0].ticker == "PYPL" and r.watchlist_changes[0].action == "add"


@pytest.mark.parametrize("raw", ['{"message": "hi"}', '{"message": "hi", "trades": null, "watchlist_changes": null}'])
def test_optional_lists_default_empty(raw):
    r = parse_response(raw)
    assert r.trades == [] and r.watchlist_changes == []


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        "not json",
        '{"trades": []}',  # missing message
        '{"message": "x", "trades": [{"ticker": "AAPL", "side": "hold", "quantity": 1}]}',
        '{"message": "x", "trades": [{"ticker": "AAPL", "side": "buy"}]}',
        '{"message": "x", "watchlist_changes": [{"ticker": "AAPL", "action": "pin"}]}',
        '{"message": "x"',  # truncated
    ],
)
def test_malformed_raises(raw):
    with pytest.raises(LLMError):
        parse_response(raw)


def test_response_format_schema_is_strict():
    schema = LLMResponseFormat.model_json_schema()
    assert set(schema["required"]) == {"message", "trades", "watchlist_changes"}
    assert schema["additionalProperties"] is False


@pytest.mark.parametrize(
    "msg, text, trades, watch",
    [
        ("Please BUY something and sell", "Mock: buying 1 AAPL.", [("AAPL", "buy", 1)], []),
        ("sell it", "Mock: selling 1 AAPL.", [("AAPL", "sell", 1)], []),
        ("add to my Watchlist", "Mock: adding PYPL to your watchlist.", [], [("PYPL", "add")]),
        ("hello", "Mock: I'm FinAlly, your AI trading assistant. How can I help?", [], []),
    ],
)
def test_mock_rules(msg, text, trades, watch):
    r = mock_response(msg)
    assert isinstance(r, ChatResponse)
    assert r.message == text
    assert [(t.ticker, t.side, t.quantity) for t in r.trades] == trades
    assert [(w.ticker, w.action) for w in r.watchlist_changes] == watch
