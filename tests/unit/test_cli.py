"""Tests for the CLI tool."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.cli_tools.main import _build_parser, main


class TestParser:
    def test_generate_command(self) -> None:
        parser = _build_parser()
        args = parser.parse_args(["generate", "Write a hello world function"])
        assert args.command == "generate"
        assert args.prompt == "Write a hello world function"

    def test_explain_command(self) -> None:
        parser = _build_parser()
        args = parser.parse_args(["explain", "test.py"])
        assert args.command == "explain"
        assert args.file == "test.py"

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

    def test_batch_command(self) -> None:
        parser = _build_parser()
        args = parser.parse_args(["batch", "prompts.txt", "-o", "out/"])
        assert args.command == "batch"
        assert args.output_dir == "out/"


class TestMain:
    def test_config_show(self, capsys: pytest.CaptureFixture[str]) -> None:
        with patch.dict("os.environ", {"DEEPSEEK_API_KEY": "sk-test"}, clear=False):
            main(["config", "--show"])
        captured = capsys.readouterr()
        assert "model:" in captured.out

    def test_missing_file_exits(self) -> None:
        with patch.dict("os.environ", {"DEEPSEEK_API_KEY": "sk-test"}, clear=False):
            with pytest.raises(SystemExit):
                main(["explain", "/nonexistent/file.py"])
