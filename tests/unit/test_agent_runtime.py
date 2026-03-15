"""Tests for the shared agent runtime and approval policy."""

from __future__ import annotations

from pathlib import Path

from src.agent.approval import ApprovalPolicy
from src.agent.runtime import AgentSession, SessionOptions
from src.agent.tools import ToolRegistry
from src.agent.types import SessionCheckpoint, ToolCall, ToolSpec
from src.api_client.models import ChatCompletionResponse
from src.utils.config import DeepSeekConfig


class FakeClient:
    def __init__(self, responses: list[dict]) -> None:
        self._responses = [ChatCompletionResponse.from_dict(item) for item in responses]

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


def test_start_pauses_before_tool_execution(tmp_path: Path) -> None:
    target = tmp_path / "approved.txt"
    client = FakeClient(
        [{"choices": [{"message": {"role": "assistant", "tool_calls": [_apply_patch_call("approved.txt")]}}]}]
    )
    session = AgentSession(client=client, config=_config_for(tmp_path), options=SessionOptions(profile="agent", cwd=tmp_path))

    result = session.start("Create approved.txt")

    assert result.status == "awaiting_approval"
    assert result.pending_approval is not None
    assert result.pending_approval.tool_name == "apply_patch"
    assert target.exists() is False
    assert any(event.kind == "approval_required" for event in result.events)
    assert all(message.role != "tool" for message in session.history)


def test_resume_approval_executes_pending_tool_once(tmp_path: Path) -> None:
    target = tmp_path / "approved.txt"
    client = FakeClient(
        [
            {"choices": [{"message": {"role": "assistant", "tool_calls": [_apply_patch_call("approved.txt")]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "Created."}}]},
        ]
    )
    session = AgentSession(client=client, config=_config_for(tmp_path), options=SessionOptions(profile="agent", cwd=tmp_path))

    first = session.start("Create approved.txt")
    second = session.resume(True)

    assert first.status == "awaiting_approval"
    assert second.status == "completed"
    assert target.read_text(encoding="utf-8") == "hello"
    assert any(event.kind == "approval_decision" and event.data["approved"] is True for event in second.events)
    assert any(event.kind == "tool_call" and "apply_patch" in event.message for event in second.events)
    assert second.final_text == "Created."


def test_resume_denial_skips_tool_execution(tmp_path: Path) -> None:
    target = tmp_path / "approved.txt"
    client = FakeClient(
        [
            {"choices": [{"message": {"role": "assistant", "tool_calls": [_apply_patch_call("approved.txt")]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "Denied path handled."}}]},
        ]
    )
    session = AgentSession(client=client, config=_config_for(tmp_path), options=SessionOptions(profile="agent", cwd=tmp_path))

    session.start("Create approved.txt")
    result = session.resume(False)

    assert result.status == "completed"
    assert target.exists() is False
    assert any(event.kind == "approval_decision" and event.data["approved"] is False for event in result.events)
    assert result.final_text == "Denied path handled."
    assert any(message.role == "tool" and "denied" in message.content.lower() for message in session.history)


def test_checkpoint_round_trip_preserves_state(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("# Demo\n", encoding="utf-8")
    client = FakeClient(
        [
            {"choices": [{"message": {"role": "assistant", "tool_calls": [_apply_patch_call("approved.txt")]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "Restored."}}]},
        ]
    )
    session = AgentSession(client=client, config=_config_for(tmp_path), options=SessionOptions(profile="agent", cwd=tmp_path))

    paused = session.start("Create approved.txt")
    checkpoint = paused.checkpoint
    assert checkpoint is not None
    checkpoint_dict = checkpoint.to_dict()

    restored = AgentSession.from_checkpoint(client, _config_for(tmp_path), SessionCheckpoint.from_dict(checkpoint_dict))
    resumed = restored.resume(False)

    assert checkpoint_dict["workspace_summary"]
    assert restored.checkpoint().workspace_summary == checkpoint_dict["workspace_summary"]
    assert restored.checkpoint().pending_approval is None
    assert resumed.final_text == "Restored."


def test_run_auto_drives_sync_approval_handler(tmp_path: Path) -> None:
    target = tmp_path / "approved.txt"
    client = FakeClient(
        [
            {"choices": [{"message": {"role": "assistant", "tool_calls": [_apply_patch_call("approved.txt")]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "Done sync."}}]},
        ]
    )
    session = AgentSession(
        client=client,
        config=_config_for(tmp_path),
        options=SessionOptions(profile="agent", cwd=tmp_path),
        approval_handler=lambda _tool, _reason: True,
    )

    events = list(session.run("Create approved.txt"))

    assert target.read_text(encoding="utf-8") == "hello"
    assert any(event.kind == "approval_required" for event in events)
    assert any(event.kind == "approval_decision" and event.data["approved"] is True for event in events)
    assert events[-1].kind == "final"
    assert events[-1].message == "Done sync."


def test_approval_policy_flags_risky_shell_command(tmp_path: Path) -> None:
    registry = ToolRegistry()
    policy = ApprovalPolicy("balanced", tmp_path)
    spec = registry.get_spec("run_shell")
    decision = policy.evaluate(spec, ToolCall(id="1", name="run_shell", arguments={"command": "git push"}))
    assert decision.requires_confirmation is True


def test_approval_policy_auto_allows_read_only(tmp_path: Path) -> None:
    spec = ToolSpec(name="read_file", description="", parameters={}, read_only=True)
    policy = ApprovalPolicy("balanced", tmp_path)
    decision = policy.evaluate(spec, ToolCall(id="1", name="read_file", arguments={"path": "README.md"}))
    assert decision.requires_confirmation is False
