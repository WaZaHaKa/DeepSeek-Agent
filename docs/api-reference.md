# API Reference

## DeepSeekClient

Synchronous client for the DeepSeek API.

### Constructor

```python
DeepSeekClient(
    api_key: str | None = None,      # Falls back to DEEPSEEK_API_KEY env var
    base_url: str | None = None,      # Default: https://api.deepseek.com
    timeout: float = 120.0,           # Request timeout in seconds
    max_retries: int = 3,             # Max retries on rate limit / connection errors
)
```

### Methods

#### `chat(prompt, *, system=None, model="deepseek-chat", temperature=0.7, max_tokens=4096)`

High-level single-turn completion. Returns `ChatCompletionResponse`.

```python
response = client.chat("Explain Python generators.")
print(response.content)
print(response.usage.total_tokens)
```

#### `chat_stream(prompt, *, system=None, model="deepseek-chat", temperature=0.7, max_tokens=4096)`

Streaming version. Yields `StreamChoice` objects.

```python
for chunk in client.chat_stream("Write a merge sort."):
    if chunk.delta_content:
        print(chunk.delta_content, end="")
```

#### `create_chat_completion(request: ChatCompletionRequest)`

Full-control completion request. Returns `ChatCompletionResponse`.

#### `create_chat_completion_stream(request: ChatCompletionRequest)`

Full-control streaming request. Yields `StreamChoice`.

---

## AsyncDeepSeekClient

Async version with identical API (methods are `async`).

```python
async with AsyncDeepSeekClient() as client:
    response = await client.chat("Hello")
```

---

## Models

### ChatMessage

| Field | Type | Description |
|-------|------|-------------|
| `role` | `"system" \| "user" \| "assistant" \| "tool"` | Message role |
| `content` | `str` | Message content |
| `name` | `str \| None` | Optional name |
| `tool_call_id` | `str \| None` | For tool responses |
| `tool_calls` | `list[dict] \| None` | Tool calls from assistant |

### ChatCompletionRequest

| Field | Type | Default |
|-------|------|---------|
| `messages` | `list[ChatMessage]` | required |
| `model` | `str` | `"deepseek-chat"` |
| `temperature` | `float` | `0.7` |
| `max_tokens` | `int` | `4096` |
| `stream` | `bool` | `False` |
| `tools` | `list[FunctionDefinition] \| None` | `None` |

### ChatCompletionResponse

| Field | Type |
|-------|------|
| `id` | `str` |
| `model` | `str` |
| `choices` | `list[Choice]` |
| `usage` | `Usage` |
| `content` | `str` (property — shortcut to first choice) |

---

## Exceptions

| Exception | Status Code | When |
|-----------|-------------|------|
| `DeepSeekError` | varies | Base class for all errors |
| `AuthenticationError` | 401 | Invalid or missing API key |
| `RateLimitError` | 429 | Too many requests |
| `InvalidRequestError` | 400 | Malformed request |
| `APIConnectionError` | — | Network failure |
| `TokenLimitError` | 400 | Exceeds model token limit |

---

## Available Models

| Model | Best For |
|-------|----------|
| `deepseek-chat` | General-purpose coding and conversation |
| `deepseek-coder` | Code generation and completion |
| `deepseek-reasoner` | Complex reasoning and problem solving |

---

## Rate Limits

The client automatically retries on rate limit errors with exponential backoff. Default: 3 retries, starting at 1 second, capped at 60 seconds.

Check DeepSeek's [pricing page](https://platform.deepseek.com/) for current rate limits and token pricing.
