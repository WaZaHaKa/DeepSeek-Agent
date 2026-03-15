"""DeepSeek API Client with sync and async support."""

from src.api_client.client import DeepSeekClient
from src.api_client.async_client import AsyncDeepSeekClient
from src.api_client.models import (
    ChatMessage,
    ChatCompletionRequest,
    ChatCompletionResponse,
    StreamChoice,
    Usage,
)
from src.api_client.exceptions import (
    DeepSeekError,
    AuthenticationError,
    RateLimitError,
    InvalidRequestError,
    APIConnectionError,
    TokenLimitError,
)

__all__ = [
    "DeepSeekClient",
    "AsyncDeepSeekClient",
    "ChatMessage",
    "ChatCompletionRequest",
    "ChatCompletionResponse",
    "StreamChoice",
    "Usage",
    "DeepSeekError",
    "AuthenticationError",
    "RateLimitError",
    "InvalidRequestError",
    "APIConnectionError",
    "TokenLimitError",
]
