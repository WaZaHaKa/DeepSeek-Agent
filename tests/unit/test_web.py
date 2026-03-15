"""Tests for the React web service and repository helpers."""

from __future__ import annotations

import subprocess
from pathlib import Path

from src.api_client.models import ChatCompletionResponse
from src.utils.config import DeepSeekConfig
from src.web.repository import RepositoryManager
from src.web.service import WebAgentService


class _FakeClient:
    def __init__(self, responses: list[dict]) -> None:
        self._responses = [ChatCompletionResponse.from_dict(item) for item in responses]

    def __enter__(self) -> _FakeClient:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def create_chat_completion(self, request: object) -> ChatCompletionResponse:
        return self._responses.pop(0)


def _config_for(tmp_path: Path) -> DeepSeekConfig:
    config = DeepSeekConfig(api_key="sk-test")
    config.agent.workspace_root = str(tmp_path)
    return config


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


def test_repository_manager_connects_local_repo(monkeypatch, tmp_path: Path) -> None:
    repo = tmp_path / "local-repo"
    (repo / ".git").mkdir(parents=True)

    def fake_run(command: list[str], cwd: str, capture_output: bool, text: bool, check: bool) -> subprocess.CompletedProcess[str]:
        if command[-2:] == ["branch", "--show-current"]:
            return subprocess.CompletedProcess(command, 0, stdout="main\n", stderr="")
        return subprocess.CompletedProcess(command, 0, stdout="## main\n", stderr="")

    monkeypatch.setattr("src.web.repository.subprocess.run", fake_run)

    manager = RepositoryManager(tmp_path / "managed")
    connection = manager.connect(str(repo))

    assert connection.source_type == "local"
    assert connection.workspace_root == str(repo.resolve())
    assert connection.branch == "main"
    assert "## main" in connection.status


def test_repository_manager_clones_github_repo(monkeypatch, tmp_path: Path) -> None:
    commands: list[list[str]] = []

    def fake_run(command: list[str], cwd: str, capture_output: bool, text: bool, check: bool) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        if command[0:2] == ["git", "clone"]:
            target = Path(command[-1])
            (target / ".git").mkdir(parents=True)
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")
        if command[-2:] == ["branch", "--show-current"]:
            return subprocess.CompletedProcess(command, 0, stdout="main\n", stderr="")
        return subprocess.CompletedProcess(command, 0, stdout="## main\n", stderr="")

    monkeypatch.setattr("src.web.repository.subprocess.run", fake_run)

    manager = RepositoryManager(tmp_path / "repos")
    connection = manager.connect("https://github.com/acme/widgets.git", branch="main")

    assert connection.source_type == "github"
    assert connection.repo_owner == "acme"
    assert connection.repo_name == "widgets"
    assert connection.cloned is True
    assert any(command[0:2] == ["git", "clone"] for command in commands)
    assert connection.workspace_root.endswith(str(Path("acme") / "widgets"))


def test_web_agent_service_start_turn_returns_checkpoint(tmp_path: Path) -> None:
    client = _FakeClient(
        [{"choices": [{"message": {"role": "assistant", "tool_calls": [_apply_patch_call("approved.txt")]}}]}]
    )
    service = WebAgentService(
        config_loader=lambda: _config_for(tmp_path),
        client_factory=lambda **_kwargs: client,
    )

    result = service.start_turn(
        {
            "prompt": "Create approved.txt",
            "workspace_root": str(tmp_path),
            "api_key": "sk-test",
            "profile": "agent",
        }
    )

    assert result["status"] == "awaiting_approval"
    assert result["pending_approval"]["tool_name"] == "apply_patch"
    assert result["checkpoint"] is not None
    assert (tmp_path / "approved.txt").exists() is False


def test_web_agent_service_resume_turn_uses_checkpoint(tmp_path: Path) -> None:
    client = _FakeClient(
        [
            {"choices": [{"message": {"role": "assistant", "tool_calls": [_apply_patch_call("approved.txt")]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "Handled from the web."}}]},
        ]
    )
    service = WebAgentService(
        config_loader=lambda: _config_for(tmp_path),
        client_factory=lambda **_kwargs: client,
    )
    start_result = service.start_turn(
        {
            "prompt": "Create approved.txt",
            "workspace_root": str(tmp_path),
            "api_key": "sk-test",
            "profile": "agent",
        }
    )

    resumed = service.resume_turn(
        {
            "checkpoint": start_result["checkpoint"],
            "approved": True,
            "workspace_root": str(tmp_path),
            "api_key": "sk-test",
        }
    )

    assert resumed["status"] == "completed"
    assert resumed["final_text"] == "Handled from the web."
    assert (tmp_path / "approved.txt").read_text(encoding="utf-8") == "hello"