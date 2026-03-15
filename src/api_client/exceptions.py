"""Custom exceptions for the DeepSeek API client."""

from __future__ import annotations


class DeepSeekError(Exception):
    """Base exception for all DeepSeek API errors."""

    def __init__(self, message: str, status_code: int | None = None, response: dict | None = None) -> None:
        self.message = message
        self.status_code = status_code
        self.response = response
        super().__init__(self.message)


class AuthenticationError(DeepSeekError):
    """Raised when the API key is invalid or missing."""

    def __init__(self, message: str = "Invalid or missing API key.", response: dict | None = None) -> None:
        super().__init__(message, status_code=401, response=response)


class RateLimitError(DeepSeekError):
    """Raised when the API rate limit is exceeded."""

    def __init__(
        self,
        message: str = "Rate limit exceeded. Please retry after a delay.",
        retry_after: float | None = None,
        response: dict | None = None,
    ) -> None:
        self.retry_after = retry_after
        super().__init__(message, status_code=429, response=response)


class InvalidRequestError(DeepSeekError):
    """Raised when the request is malformed or contains invalid parameters."""

    def __init__(self, message: str = "Invalid request.", response: dict | None = None) -> None:
        super().__init__(message, status_code=400, response=response)


class APIConnectionError(DeepSeekError):
    """Raised when a connection to the API cannot be established."""

    def __init__(self, message: str = "Failed to connect to DeepSeek API.") -> None:
        super().__init__(message)


class TokenLimitError(DeepSeekError):
    """Raised when the request exceeds the model's token limit."""

    def __init__(self, message: str = "Request exceeds the maximum token limit.") -> None:
        super().__init__(message, status_code=400)
