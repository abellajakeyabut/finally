"""LLM call (LiteLLM -> OpenRouter -> Cerebras) and the deterministic mock."""

import asyncio
import os

from litellm import completion

from .schema import ChatResponse, LLMResponseFormat

MODEL = "openrouter/openai/gpt-oss-120b"
EXTRA_BODY = {"provider": {"order": ["cerebras"]}}
TIMEOUT_SECONDS = 30


class LLMError(Exception):
    """Any failure to get a valid structured response from the LLM."""


def mock_enabled() -> bool:
    return os.environ.get("LLM_MOCK", "").strip().lower() == "true"


def mock_response(user_message: str) -> ChatResponse:
    """Deterministic rules from DECISIONS.md §6, checked in order."""
    text = user_message.lower()
    if "buy" in text:
        return ChatResponse(
            message="Mock: buying 1 AAPL.",
            trades=[{"ticker": "AAPL", "side": "buy", "quantity": 1}],
        )
    if "sell" in text:
        return ChatResponse(
            message="Mock: selling 1 AAPL.",
            trades=[{"ticker": "AAPL", "side": "sell", "quantity": 1}],
        )
    if "watch" in text:
        return ChatResponse(
            message="Mock: adding PYPL to your watchlist.",
            watchlist_changes=[{"ticker": "PYPL", "action": "add"}],
        )
    return ChatResponse(message="Mock: I'm FinAlly, your AI trading assistant. How can I help?")


def _call_llm_sync(messages: list[dict]) -> str:
    response = completion(
        model=MODEL,
        messages=messages,
        response_format=LLMResponseFormat,
        reasoning_effort="low",
        extra_body=EXTRA_BODY,
        timeout=TIMEOUT_SECONDS,
    )
    return response.choices[0].message.content


def parse_response(raw: str | None) -> ChatResponse:
    if not raw:
        raise LLMError("Empty LLM response")
    try:
        return ChatResponse.model_validate_json(raw)
    except ValueError as e:
        raise LLMError(f"Invalid structured output: {e}") from e


async def get_response(messages: list[dict]) -> ChatResponse:
    """Call the LLM off the event loop and parse its structured output. Raises LLMError."""
    try:
        raw = await asyncio.to_thread(_call_llm_sync, messages)
    except Exception as e:  # network, auth, timeout, provider errors
        raise LLMError(f"LLM call failed: {e}") from e
    return parse_response(raw)
