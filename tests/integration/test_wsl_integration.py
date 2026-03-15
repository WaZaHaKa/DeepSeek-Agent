"""Integration tests for WSL environment compatibility.

These tests verify that the project works correctly in a WSL environment.
They are safe to run outside WSL as well (they will skip WSL-specific checks).
"""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def is_wsl() -> bool:
    try:
        return "microsoft" in Path("/proc/version").read_text().lower()
    except FileNotFoundError:
        return False


class TestProjectStructure:
    def test_required_files_exist(self) -> None:
        required = [
            "pyproject.toml",
            "README.md",
            "LICENSE",
            ".gitignore",
            ".env.example",
            "src/__init__.py",
            "src/api_client/__init__.py",
            "src/api_client/client.py",
            "src/api_client/async_client.py",
            "src/utils/__init__.py",
            "src/cli_tools/main.py",
            "scripts/setup-wsl.sh",
        ]
        for rel_path in required:
            assert (PROJECT_ROOT / rel_path).exists(), f"Missing: {rel_path}"

    def test_scripts_are_executable(self) -> None:
        if platform.system() == "Windows":
            pytest.skip("Executable bit not applicable on Windows")
        for script in (PROJECT_ROOT / "scripts").glob("*.sh"):
            assert os.access(script, os.X_OK), f"{script.name} is not executable"


class TestLineEndings:
    def test_python_files_use_lf(self) -> None:
        for py_file in PROJECT_ROOT.rglob("*.py"):
            if ".venv" in str(py_file) or "node_modules" in str(py_file):
                continue
            content = py_file.read_bytes()
            assert b"\r\n" not in content, f"{py_file} has CRLF line endings"


class TestImports:
    def test_api_client_importable(self) -> None:
        from src.api_client import DeepSeekClient, AsyncDeepSeekClient
        assert DeepSeekClient is not None
        assert AsyncDeepSeekClient is not None

    def test_utils_importable(self) -> None:
        from src.utils import estimate_tokens, load_config
        assert estimate_tokens is not None
        assert load_config is not None

    def test_cli_importable(self) -> None:
        from src.cli_tools.main import main
        assert main is not None


@pytest.mark.skipif(not is_wsl(), reason="WSL-only test")
class TestWSLSpecific:
    def test_wsl_interop(self) -> None:
        result = subprocess.run(
            ["wslpath", "-w", "/home"],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0

    def test_windows_path_accessible(self) -> None:
        assert Path("/mnt/c").exists()
