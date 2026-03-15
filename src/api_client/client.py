"""Synchronous DeepSeek API client with retry logic and rate limiting."""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Generator
from typing import Any

import httpx

from src.api_client.exceptions import (
    APIConnectionError,
    AuthenticationError,
    DeepSeekError,
    InvalidRequestError,
    RateLimitError,
    TokenLimitError,
)
from src.api_client.models import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessage,
    StreamChoice,
)

logger = logging.getLogger(__name__)

_DEFAULT_BASE_URL = "https://api.deepseek.com"
_DEFAULT_TIMEOUT = 120.0
_MAX_RETRIES = 3
_RETRY_BASE_DELAY = 1.0
_RETRY_MAX_DELAY = 60.0


class DeepSeekClient:
    """Synchronous client for the DeepSeek API.

    Usage::

        client = DeepSeekClient(api_key="sk-...")
        response = client.chat("Explain Python decorators.")
        print(response.content)
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = _DEFAULT_TIMEOUT,
        max_retries: int = _MAX_RETRIES,
    ) -> None:
        self.base_url = (base_url or os.environ.get("DEEPSEEK_API_BASE", _DEFAULT_BASE_URL)).rstrip("/")
        # Allow empty API key for local providers (Ollama, LM Studio, etc.)
        self.api_key = api_key or os.environ.get("DEEPSEEK_API_KEY", "")
        if not self.api_key and "localhost" not in self.base_url and "127.0.0.1" not in self.base_url:
            raise AuthenticationError("No API key provided. Set DEEPSEEK_API_KEY or pass api_key=.")
        self.timeout = timeout
        self.max_retries = max_retries
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=self.timeout,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )

    # -- public helpers -------------------------------------------------------

    def chat(
        self,
        prompt: str,
        *,
        system: str | None = None,
        model: str = "deepseek-chat",
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> ChatCompletionResponse:
        """High-level convenience method for a single-turn chat."""
        messages: list[ChatMessage] = []
        if system:
            messages.append(ChatMessage(role="system", content=system))
        messages.append(ChatMessage(role="user", content=prompt))
        return self.create_chat_completion(
            ChatCompletionRequest(messages=messages, model=model, temperature=temperature, max_tokens=max_tokens)
        )

    def chat_stream(
        self,
        prompt: str,
        *,
        system: str | None = None,
        model: str = "deepseek-chat",
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> Generator[StreamChoice, None, None]:
        """High-level convenience method for streaming a single-turn chat."""
        messages: list[ChatMessage] = []
        if system:
            messages.append(ChatMessage(role="system", content=system))
        messages.append(ChatMessage(role="user", content=prompt))
        yield from self.create_chat_completion_stream(
            ChatCompletionRequest(
                messages=messages, model=model, temperature=temperature, max_tokens=max_tokens, stream=True
            )
        )

    # -- core API methods -----------------------------------------------------

    def create_chat_completion(self, request: ChatCompletionRequest) -> ChatCompletionResponse:
        """Send a chat completion request and return the parsed response."""
        request.stream = False
        data = self._post_with_retry("/chat/completions", request.to_dict())
        return ChatCompletionResponse.from_dict(data)

    def create_chat_completion_stream(
        self, request: ChatCompletionRequest
    ) -> Generator[StreamChoice, None, None]:
        """Send a streaming chat completion request and yield chunks."""
        request.stream = True
        yield from self._post_stream("/chat/completions", request.to_dict())

    # -- internal -------------------------------------------------------------

    def _post_with_retry(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = self._client.post(path, json=payload)
                return self._handle_response(resp)
            except RateLimitError as exc:
                last_exc = exc
                delay = exc.retry_after or min(_RETRY_BASE_DELAY * (2**attempt), _RETRY_MAX_DELAY)
                logger.warning("Rate limited (attempt %d/%d). Retrying in %.1fs.", attempt + 1, self.max_retries, delay)
                time.sleep(delay)
            except (httpx.ConnectError, httpx.ReadTimeout, httpx.WriteTimeout) as exc:
                last_exc = exc
                delay = min(_RETRY_BASE_DELAY * (2**attempt), _RETRY_MAX_DELAY)
                logger.warning("Connection error (attempt %d/%d): %s", attempt + 1, self.max_retries, exc)
                time.sleep(delay)
        raise APIConnectionError(f"Failed after {self.max_retries + 1} attempts: {last_exc}")

    def _post_stream(self, path: str, payload: dict[str, Any]) -> Generator[StreamChoice, None, None]:
        try:
            with self._client.stream("POST", path, json=payload) as resp:
                if resp.status_code != 200:
                    body = json.loads(resp.read())
                    self._raise_for_status(resp.status_code, body)
                for line in resp.iter_lines():
                    if not line or not line.startswith("data: "):
                        continue
                    data_str = line[len("data: "):]
                    if data_str.strip() == "[DONE]":
                        return
                    chunk = json.loads(data_str)
                    for choice_data in chunk.get("choices", []):
                        yield StreamChoice.from_dict(choice_data)
        except (httpx.ConnectError, httpx.ReadTimeout) as exc:
            raise APIConnectionError(str(exc)) from exc

    @staticmethod
    def _handle_response(resp: httpx.Response) -> dict[str, Any]:
        body: dict[str, Any] = resp.json()
        if resp.status_code == 200:
            return body
        DeepSeekClient._raise_for_status(resp.status_code, body)
        return {}  # unreachable

    @staticmethod
    def _raise_for_status(status_code: int, body: dict[str, Any]) -> None:
        error_msg = body.get("error", {}).get("message", str(body))
        if status_code == 401:
            raise AuthenticationError(error_msg, response=body)
        if status_code == 429:
            raise RateLimitError(error_msg, response=body)
        if status_code == 400:
            if "token" in error_msg.lower():
                raise TokenLimitError(error_msg)
            raise InvalidRequestError(error_msg, response=body)
        raise DeepSeekError(error_msg, status_code=status_code, response=body)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> DeepSeekClient:
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()
