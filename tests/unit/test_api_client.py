"""Tests for the synchronous DeepSeek API client."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pytest

from src.api_client.client import DeepSeekClient
from src.api_client.exceptions import (
    APIConnectionError,
    AuthenticationError,
    InvalidRequestError,
    RateLimitError,
)


class TestClientInit:
    def test_requires_api_key(self) -> None:
        with patch.dict("os.environ", {}, clear=True):
            with pytest.raises(AuthenticationError):
                DeepSeekClient(api_key="")

    def test_uses_env_key(self) -> None:
        with patch.dict("os.environ", {"DEEPSEEK_API_KEY": "sk-env"}):
            client = DeepSeekClient()
            assert client.api_key == "sk-env"
            client.close()

    def test_explicit_key_overrides_env(self) -> None:
        with patch.dict("os.environ", {"DEEPSEEK_API_KEY": "sk-env"}):
            client = DeepSeekClient(api_key="sk-explicit")
            assert client.api_key == "sk-explicit"
            client.close()


class TestChatCompletion:
    def test_successful_response(self, api_key: str, mock_completion_response: dict[str, Any]) -> None:
        mock_resp = MagicMock(spec=httpx.Response)
        mock_resp.status_code = 200
        mock_resp.json.return_value = mock_completion_response

        with patch.object(httpx.Client, "post", return_value=mock_resp):
            client = DeepSeekClient(api_key=api_key)
            result = client.chat("Hello")
            assert result.content == "Hello! How can I help you today?"
            assert result.usage.total_tokens == 30
            client.close()

    def test_auth_error(self, api_key: str) -> None:
        mock_resp = MagicMock(spec=httpx.Response)
        mock_resp.status_code = 401
        mock_resp.json.return_value = {"error": {"message": "Invalid API key"}}

        with patch.object(httpx.Client, "post", return_value=mock_resp):
            client = DeepSeekClient(api_key=api_key)
            with pytest.raises(AuthenticationError, match="Invalid API key"):
                client.chat("Hello")
            client.close()

    def test_rate_limit_retries(self, api_key: str, mock_completion_response: dict[str, Any]) -> None:
        rate_limit_resp = MagicMock(spec=httpx.Response)
        rate_limit_resp.status_code = 429
        rate_limit_resp.json.return_value = {"error": {"message": "Rate limited"}}

        ok_resp = MagicMock(spec=httpx.Response)
        ok_resp.status_code = 200
        ok_resp.json.return_value = mock_completion_response

        with patch.object(httpx.Client, "post", side_effect=[rate_limit_resp, ok_resp]):
            with patch("src.api_client.client.time.sleep"):
                client = DeepSeekClient(api_key=api_key, max_retries=2)
                result = client.chat("Hello")
                assert result.content == "Hello! How can I help you today?"
                client.close()

    def test_connection_error_retries_exhausted(self, api_key: str) -> None:
        with patch.object(httpx.Client, "post", side_effect=httpx.ConnectError("fail")):
            with patch("src.api_client.client.time.sleep"):
                client = DeepSeekClient(api_key=api_key, max_retries=1)
                with pytest.raises(APIConnectionError):
                    client.chat("Hello")
                client.close()

    def test_invalid_request(self, api_key: str) -> None:
        mock_resp = MagicMock(spec=httpx.Response)
        mock_resp.status_code = 400
        mock_resp.json.return_value = {"error": {"message": "Invalid parameter"}}

        with patch.object(httpx.Client, "post", return_value=mock_resp):
            client = DeepSeekClient(api_key=api_key)
            with pytest.raises(InvalidRequestError):
                client.chat("Hello")
            client.close()


class TestContextManager:
    def test_context_manager(self, api_key: str) -> None:
        with DeepSeekClient(api_key=api_key) as client:
            assert client.api_key == api_key
