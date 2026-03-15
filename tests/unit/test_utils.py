"""Tests for utility modules."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from src.api_client.models import ChatMessage
from src.utils.config import DeepSeekConfig, load_config, update_config_value
from src.utils.formatting import extract_code_blocks, format_code, highlight_code, truncate
from src.utils.tokens import check_token_limit, count_messages_tokens, estimate_tokens


class TestTokenEstimation:
    def test_estimate_tokens_basic(self) -> None:
        assert estimate_tokens("hello world") >= 1

    def test_estimate_tokens_empty(self) -> None:
        assert estimate_tokens("") == 1

    def test_count_messages_tokens(self) -> None:
        messages = [
            ChatMessage(role="system", content="You are helpful."),
            ChatMessage(role="user", content="Hi"),
        ]
        tokens = count_messages_tokens(messages)
        assert tokens > 0

    def test_check_token_limit_within(self) -> None:
        messages = [ChatMessage(role="user", content="Hi")]
        assert check_token_limit(messages, max_tokens=100000, response_tokens=4096)

    def test_check_token_limit_exceeded(self) -> None:
        messages = [ChatMessage(role="user", content="x" * 100000)]
        assert not check_token_limit(messages, max_tokens=100, response_tokens=4096)


class TestFormatting:
    def test_format_code(self) -> None:
        result = format_code("  def foo():\n    pass")
        assert result == "def foo():\n  pass"

    def test_highlight_code(self) -> None:
        result = highlight_code("print('hi')", "python")
        assert result.startswith("```python")
        assert result.endswith("```")

    def test_extract_code_blocks(self) -> None:
        text = "Here is code:\n```python\ndef foo():\n    pass\n```\nDone."
        blocks = extract_code_blocks(text)
        assert len(blocks) == 1
        assert blocks[0][0] == "python"
        assert "def foo" in blocks[0][1]

    def test_extract_code_blocks_no_language(self) -> None:
        text = "```\nhello\n```"
        blocks = extract_code_blocks(text)
        assert blocks[0][0] == "text"

    def test_truncate_short(self) -> None:
        assert truncate("hello", 10) == "hello"

    def test_truncate_long(self) -> None:
        result = truncate("a" * 100, 20)
        assert len(result) == 20
        assert result.endswith("...")


class TestConfig:
    def test_load_defaults(self, tmp_path: Path) -> None:
        with patch.dict("os.environ", {}, clear=True):
            config = load_config(tmp_path / "nonexistent.yaml")
            assert config.model == "deepseek-chat"
            assert config.temperature == 0.7
            assert config.agent.approval_mode == "balanced"

    def test_env_override(self, tmp_path: Path) -> None:
        with patch.dict("os.environ", {"DEEPSEEK_MODEL": "deepseek-coder"}, clear=True):
            config = load_config(tmp_path / "nonexistent.yaml")
            assert config.model == "deepseek-coder"

    def test_file_config(self, tmp_path: Path) -> None:
        config_file = tmp_path / "config.yaml"
        config_file.write_text("model: deepseek-reasoner\ntemperature: 0.3\nagent:\n  approval_mode: ask\n")
        with patch.dict("os.environ", {}, clear=True):
            config = load_config(config_file)
            assert config.model == "deepseek-reasoner"
            assert config.temperature == 0.3
            assert config.agent.approval_mode == "ask"

    def test_update_config_value_nested(self) -> None:
        config = DeepSeekConfig()
        update_config_value(config, "agent.enabled_tools", "read_file,search_text")
        assert config.agent.enabled_tools == ["read_file", "search_text"]
