"""Token estimation utilities for DeepSeek models."""

from __future__ import annotations

from src.api_client.models import ChatMessage

# Rough estimate: ~4 characters per token for English text.
_CHARS_PER_TOKEN = 4
# Overhead tokens per message (role, formatting).
_MSG_OVERHEAD = 4


def estimate_tokens(text: str) -> int:
    """Return an approximate token count for *text*.

    This is a heuristic; for exact counts use the model's tokenizer.
    """
    return max(1, len(text) // _CHARS_PER_TOKEN)


def count_messages_tokens(messages: list[ChatMessage]) -> int:
    """Estimate total tokens for a list of chat messages."""
    total = 0
    for msg in messages:
        total += _MSG_OVERHEAD + estimate_tokens(msg.content)
    # Final assistant-reply priming.
    total += 3
    return total


def check_token_limit(messages: list[ChatMessage], max_tokens: int, response_tokens: int = 4096) -> bool:
    """Return ``True`` if the messages plus the response fit within *max_tokens*."""
    return count_messages_tokens(messages) + response_tokens <= max_tokens
