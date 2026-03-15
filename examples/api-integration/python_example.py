"""DeepSeek API integration examples in Python.

Run:
    python examples/api-integration/python_example.py
"""

from __future__ import annotations

import asyncio
import os
import sys

# Ensure the project root is importable.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.api_client.client import DeepSeekClient
from src.api_client.async_client import AsyncDeepSeekClient
from src.api_client.models import ChatCompletionRequest, ChatMessage, FunctionDefinition


def example_basic_completion() -> None:
    """Basic single-turn completion."""
    print("═══ Basic Completion ═══")
    with DeepSeekClient() as client:
        response = client.chat("Write a Python function that checks if a number is prime.")
        print(response.content)
        print(f"\nTokens used: {response.usage.total_tokens}")
    print()


def example_streaming() -> None:
    """Streaming response."""
    print("═══ Streaming ═══")
    with DeepSeekClient() as client:
        for chunk in client.chat_stream("Write a quicksort implementation in Python."):
            if chunk.delta_content:
                sys.stdout.write(chunk.delta_content)
                sys.stdout.flush()
    print("\n")


def example_chat_conversation() -> None:
    """Multi-turn conversation."""
    print("═══ Multi-Turn Chat ═══")
    messages = [
        ChatMessage(role="system", content="You are a helpful coding assistant."),
        ChatMessage(role="user", content="What is a decorator in Python?"),
    ]
    with DeepSeekClient() as client:
        req = ChatCompletionRequest(messages=messages, max_tokens=512)
        resp = client.create_chat_completion(req)
        print(f"Assistant: {resp.content[:200]}...\n")

        # Follow-up.
        messages.append(ChatMessage(role="assistant", content=resp.content))
        messages.append(ChatMessage(role="user", content="Show me an example of a caching decorator."))
        req2 = ChatCompletionRequest(messages=messages, max_tokens=1024)
        resp2 = client.create_chat_completion(req2)
        print(f"Assistant: {resp2.content[:300]}...\n")


def example_function_calling() -> None:
    """Function/tool calling."""
    print("═══ Function Calling ═══")
    tools = [
        FunctionDefinition(
            name="get_weather",
            description="Get the current weather in a location.",
            parameters={
                "type": "object",
                "properties": {
                    "location": {"type": "string", "description": "City and state, e.g. 'San Francisco, CA'"},
                    "unit": {"type": "string", "enum": ["celsius", "fahrenheit"]},
                },
                "required": ["location"],
            },
        )
    ]
    messages = [ChatMessage(role="user", content="What's the weather in London?")]
    with DeepSeekClient() as client:
        req = ChatCompletionRequest(messages=messages, tools=tools)
        resp = client.create_chat_completion(req)
        if resp.choices and resp.choices[0].message.tool_calls:
            print("Model wants to call:", resp.choices[0].message.tool_calls)
        else:
            print(resp.content)
    print()


async def example_async() -> None:
    """Async API usage."""
    print("═══ Async Client ═══")
    async with AsyncDeepSeekClient() as client:
        response = await client.chat("What are Python type hints?")
        print(response.content[:300] + "...\n")


def example_error_handling() -> None:
    """Demonstrate error handling patterns."""
    print("═══ Error Handling ═══")
    from src.api_client.exceptions import AuthenticationError, RateLimitError, DeepSeekError

    try:
        client = DeepSeekClient(api_key="invalid-key")
        client.chat("test")
    except AuthenticationError as e:
        print(f"Auth error (expected): {e.message}")
    except RateLimitError as e:
        print(f"Rate limited — retry after: {e.retry_after}s")
    except DeepSeekError as e:
        print(f"API error [{e.status_code}]: {e.message}")
    print()


if __name__ == "__main__":
    print("\nDeepSeek API — Python Examples\n")
    example_basic_completion()
    example_streaming()
    example_chat_conversation()
    example_function_calling()
    asyncio.run(example_async())
    example_error_handling()
