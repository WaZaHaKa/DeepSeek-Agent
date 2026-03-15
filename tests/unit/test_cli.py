"""Tests for the CLI tool."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from src.api_client.models import ChatCompletionResponse
from src.cli_tools.main import _build_parser, main
from src.utils.config import DeepSeekConfig


class _FakeClient:
    def __init__(self, responses: list[dict]) -> None:
        self._responses = [ChatCompletionResponse.from_dict(item) for item in responses]

    def __enter__(self) -> _FakeClient:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def create_chat_completion(self, request: object) -> ChatCompletionResponse:
        return self._responses.pop(0)


def _apply_patch_call(path: str) -> dict:
    return {
        "id": "call_1",
        "type": "function",
        "function": {
            "name": "apply_patch",
            "arguments": (
                '{"path": "' + path + '", "create_if_missing": true, '
                '"edits": [{"new_text": "hello"}]}'
            ),
        },
    }


class TestParser:
    def test_agent_command(self) -> None:
        parser = _build_parser()
        args = parser.parse_args(["agent", "inspect this repo", "--plan", "--cwd", "."])
        assert args.command == "agent"
        assert args.plan is True
        assert args.cwd == "."

    def test_web_command(self) -> None:
        parser = _build_parser()
        args = parser.parse_args(["web", "--host", "0.0.0.0", "--port", "8080"])
        assert args.command == "web"
        assert args.host == "0.0.0.0"
        assert args.port == 8080

    def test_generate_command(self) -> None:
        parser = _build_parser()
        args = parser.parse_args(["generate", "Write a hello world function"])
        assert args.command == "generate"
        assert args.prompt == "Write a hello world function"

    def test_test_command_with_framework(self) -> None:
        parser = _build_parser()
        args = parser.parse_args(["test", "app.py", "-f", "unittest"])
        assert args.command == "test"
        assert args.framework == "unittest"

    def test_config_show(self) -> None:
        parser = _build_parser()
        args = parser.parse_args(["config", "--show"])
        assert args.command == "config"
        assert args.show is True


class TestMain:
    def test_config_show(self, capsys: pytest.CaptureFixture[str]) -> None:
        with patch("src.cli_tools.main.load_config", return_value=DeepSeekConfig()):
            main(["config", "--show"])
        captured = capsys.readouterr()
        assert "model:" in captured.out
        assert "agent:" in captured.out

    def test_nested_config_set(self) -> None:
        config = DeepSeekConfig()
        with patch("src.cli_tools.main.load_config", return_value=config):
            with patch("src.cli_tools.main.save_config") as save_config:
                main(["config", "--set", "agent.approval_mode=ask"])
        assert config.agent.approval_mode == "ask"
        save_config.assert_called_once()

    def test_web_command_starts_react_server(self) -> None:
        with patch("src.cli_tools.main.load_config", return_value=DeepSeekConfig()):
            with patch("src.cli_tools.main.serve_react_app") as serve_react_app:
                main(["web", "--host", "127.0.0.1", "--port", "9000", "--repos-root", "repos"])
        serve_react_app.assert_called_once_with(
            host="127.0.0.1",
            port=9000,
            repos_root="repos",
            static_dir=None,
        )

    def test_agent_command_handles_approval_synchronously(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        target = tmp_path / "approved.txt"
        config = DeepSeekConfig(api_key="sk-test")
        config.agent.workspace_root = str(tmp_path)
        fake_client = _FakeClient(
            [
                {"choices": [{"message": {"role": "assistant", "tool_calls": [_apply_patch_call("approved.txt")]}}]},
                {"choices": [{"message": {"role": "assistant", "content": "Finished synchronously."}}]},
            ]
        )

        with patch("src.cli_tools.main.load_config", return_value=config):
            with patch("src.cli_tools.main._get_client", return_value=fake_client):
                with patch("builtins.input", return_value="y"):
                    main(["agent", "Create approved.txt", "--cwd", str(tmp_path)])

        captured = capsys.readouterr()
        assert "Finished synchronously." in captured.out
        assert target.read_text(encoding="utf-8") == "hello"