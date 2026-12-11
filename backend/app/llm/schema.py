"""Structured output schema for the FinAlly assistant (DECISIONS.md §6)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _norm_ticker(v):
    return v.strip().upper() if isinstance(v, str) else v


def _norm_word(v):
    return v.strip().lower() if isinstance(v, str) else v


class TradeAction(BaseModel):
    ticker: str
    side: Literal["buy", "sell"]
    quantity: float

    _ticker = field_validator("ticker", mode="before")(_norm_ticker)
    _side = field_validator("side", mode="before")(_norm_word)


class WatchlistAction(BaseModel):
    ticker: str
    action: Literal["add", "remove"]

    _ticker = field_validator("ticker", mode="before")(_norm_ticker)
    _action = field_validator("action", mode="before")(_norm_word)


class ChatResponse(BaseModel):
    """What the LLM (or the mock) returns. Lists are optional when parsing."""

    message: str
    trades: list[TradeAction] = Field(default_factory=list)
    watchlist_changes: list[WatchlistAction] = Field(default_factory=list)

    @field_validator("trades", "watchlist_changes", mode="before")
    @classmethod
    def _none_to_empty(cls, v):
        return [] if v is None else v


# Schema sent as ``response_format``. Strict JSON-schema mode requires every property
# to be required, so this variant has no defaults; parsing uses the lenient ChatResponse.
# (No docstring: it would be sent to the model as the schema description.)
class LLMResponseFormat(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str
    trades: list[TradeAction]
    watchlist_changes: list[WatchlistAction]
