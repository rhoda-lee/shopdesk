"""The agent loop: send the conversation to Claude, run any tools it asks for, repeat until it answers."""
import json
import os

import anthropic
from dotenv import load_dotenv

load_dotenv()  # reads ANTHROPIC_API_KEY from .env

from .prompts import SYSTEM_PROMPT
from .tools import TOOLS, run_tool

MODEL = os.getenv("MODEL", "claude-haiku-5-5")
MAX_TOOL_ROUNDS = 6
MAX_HISTORY_MESSAGES = 30  # keeps long chats cheap

_client = None


def get_client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
    return _client


def _trim(history: list) -> list:
    """Keep the last N messages, starting on a plain user turn so no tool_result is orphaned."""
    if len(history) <= MAX_HISTORY_MESSAGES:
        return history
    trimmed = history[-MAX_HISTORY_MESSAGES:]
    while trimmed and not (trimmed[0]["role"] == "user" and isinstance(trimmed[0]["content"], str)):
        trimmed = trimmed[1:]
    return trimmed


def run_agent(history: list, user_message: str) -> tuple[str, list, list]:
    """Run one customer turn.

    Returns (reply_text, updated_history, tool_trace). tool_trace lists every tool
    call made this turn; the evals use it to check the agent picked the right tools.
    """
    messages = _trim(history) + [{"role": "user", "content": user_message}]
    trace = []

    for _ in range(MAX_TOOL_ROUNDS):
        response = get_client().messages.create(
            model=MODEL,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        )
        assistant_content = [block.model_dump(exclude_none=True) for block in response.content]
        messages.append({"role": "assistant", "content": assistant_content})

        if response.stop_reason != "tool_use":
            text = "".join(b.text for b in response.content if b.type == "text").strip()
            return text, messages, trace

        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                result = run_tool(block.name, block.input)
                trace.append({"tool": block.name, "input": block.input, "output": result})
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(result),
                        "is_error": "error" in result,
                    }
                )
        messages.append({"role": "user", "content": tool_results})

    fallback = "Sorry, I couldn't finish that. A team member will follow up with you on WhatsApp."
    messages.append({"role": "assistant", "content": [{"type": "text", "text": fallback}]})
    return fallback, messages, trace
