"""POST /api/chat and GET /api/chat/history (DECISIONS.md §4, §6)."""

import json
import logging

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app import db
from app.portfolio import service

from . import client
from .executor import execute_actions
from .prompt import HISTORY_LIMIT, build_context, build_messages

log = logging.getLogger(__name__)

router = APIRouter()

LLM_UNAVAILABLE = "The AI assistant is unavailable right now. Please try again."


class ChatRequest(BaseModel):
    message: str


def _decode_actions(row: dict) -> dict:
    actions = row.get("actions")
    if isinstance(actions, str):
        try:
            row = {**row, "actions": json.loads(actions)}
        except ValueError:
            row = {**row, "actions": None}
    return row


@router.post("/api/chat")
async def chat(body: ChatRequest, request: Request) -> dict:
    user_message = body.message.strip()
    if not user_message:
        raise HTTPException(status_code=400, detail="Message must not be empty")

    cache = request.app.state.prices
    market = request.app.state.market

    # Prior turns first, so the new message is not counted twice.
    history = db.get_chat_history(HISTORY_LIMIT)
    db.add_chat_message("user", user_message)

    if client.mock_enabled():
        response = client.mock_response(user_message)
    else:
        try:
            context = build_context(cache, service.portfolio_summary(cache))
            messages = build_messages(context, history, user_message)
            response = await client.get_response(messages)
        except client.LLMError as e:
            log.warning("Chat LLM failure: %s", e)
            raise HTTPException(status_code=502, detail=LLM_UNAVAILABLE) from e

    actions = await execute_actions(response, cache, market)
    db.add_chat_message("assistant", response.message, actions)
    return {"message": response.message, "actions": actions}


@router.get("/api/chat/history")
def chat_history() -> list[dict]:
    return [_decode_actions(row) for row in db.get_chat_history(50)]
