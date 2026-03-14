"""Tests for data models."""

from __future__ import annotations

from src.api_client.models import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessage,
    FunctionDefinition,
    StreamChoice,
    Usage,
)


class TestChatMessage:
    def test_to_dict_basic(self) -> None:
        msg = ChatMessage(role="user", content="hello")
        assert msg.to_dict() == {"role": "user", "content": "hello"}

    def test_to_dict_with_optional_fields(self) -> None:
        msg = ChatMessage(role="tool", content="result", tool_call_id="call_1")
        d = msg.to_dict()
        assert d["tool_call_id"] == "call_1"

    def test_to_dict_omits_none(self) -> None:
        msg = ChatMessage(role="user", content="hi")
        d = msg.to_dict()
        assert "name" not in d
        assert "tool_call_id" not in d


class TestChatCompletionRequest:
    def test_to_dict(self) -> None:
        req = ChatCompletionRequest(
            messages=[ChatMessage(role="user", content="test")],
            model="deepseek-chat",
            temperature=0.5,
        )
        d = req.to_dict()
        assert d["model"] == "deepseek-chat"
        assert d["temperature"] == 0.5
        assert len(d["messages"]) == 1

    def test_with_tools(self) -> None:
        tool = FunctionDefinition(
            name="get_time",
            description="Get current time",
            parameters={"type": "object", "properties": {}},
        )
        req = ChatCompletionRequest(
            messages=[ChatMessage(role="user", content="test")],
            tools=[tool],
        )
        d = req.to_dict()
        assert len(d["tools"]) == 1
        assert d["tools"][0]["function"]["name"] == "get_time"


class TestUsage:
    def test_from_dict(self) -> None:
        u = Usage.from_dict({"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30})
        assert u.prompt_tokens == 10
        assert u.total_tokens == 30

    def test_from_empty_dict(self) -> None:
        u = Usage.from_dict({})
        assert u.total_tokens == 0


class TestStreamChoice:
    def test_from_dict_with_content(self) -> None:
        sc = StreamChoice.from_dict({"index": 0, "delta": {"content": "hi"}, "finish_reason": None})
        assert sc.delta_content == "hi"
        assert sc.finish_reason is None

    def test_from_dict_finish(self) -> None:
        sc = StreamChoice.from_dict({"index": 0, "delta": {}, "finish_reason": "stop"})
        assert sc.finish_reason == "stop"
        assert sc.delta_content is None


class TestChatCompletionResponse:
    def test_from_dict(self, mock_completion_response: dict) -> None:
        resp = ChatCompletionResponse.from_dict(mock_completion_response)
        assert resp.id == "chatcmpl-test123"
        assert resp.model == "deepseek-chat"
        assert len(resp.choices) == 1
        assert resp.content == "Hello! How can I help you today?"
        assert resp.usage.total_tokens == 30

    def test_content_empty_choices(self) -> None:
        resp = ChatCompletionResponse.from_dict({"choices": []})
        assert resp.content == ""
