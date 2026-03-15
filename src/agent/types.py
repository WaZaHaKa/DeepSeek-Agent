"""Core types for agent sessions, profiles, tools, and events."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Literal

EventKind = Literal[
    "status",
    "tool_call",
    "tool_result",
    "approval_required",
    "approval_decision",
    "final",
    "error",
]

SessionStatus = Literal["running", "awaiting_approval", "completed", "error"]


@dataclass
class ToolCall:
    """A normalized tool call emitted by the model or JSON fallback envelope."""

    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "arguments": self.arguments,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ToolCall:
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "")),
            arguments=dict(data.get("arguments", {})),
        )

    @classmethod
    def from_api(cls, raw: dict[str, Any], *, fallback_id: str) -> ToolCall:
        function = raw.get("function", {})
        arguments_text = function.get("arguments", "{}")
        try:
            arguments = json.loads(arguments_text) if isinstance(arguments_text, str) else dict(arguments_text)
        except json.JSONDecodeError:
            arguments = {"raw": arguments_text}
        return cls(
            id=raw.get("id", fallback_id),
            name=function.get("name", raw.get("name", "")),
            arguments=arguments,
        )


@dataclass
class ToolResult:
    """Structured outcome returned from a tool execution."""

    name: str
    content: str
    success: bool = True
    truncated: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_model_payload(self) -> str:
        payload = {
            "tool": self.name,
            "success": self.success,
            "truncated": self.truncated,
            "metadata": self.metadata,
            "content": self.content,
        }
        return json.dumps(payload, ensure_ascii=True)


@dataclass
class ToolSpec:
    """Description of a tool exposed to the model."""

    name: str
    description: str
    parameters: dict[str, Any]
    read_only: bool = False
    destructive: bool = False
    requires_network: bool = False
    uses_shell: bool = False


@dataclass
class AgentEvent:
    """A single event emitted from the shared session runtime."""

    kind: EventKind
    message: str
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "message": self.message,
            "data": self.data,
        }


@dataclass
class PendingApproval:
    """Approval details needed to resume a paused session."""

    tool_call_id: str
    tool_name: str
    arguments: dict[str, Any]
    reason: str
    allow_outside_workspace: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool_call_id": self.tool_call_id,
            "tool_name": self.tool_name,
            "arguments": self.arguments,
            "reason": self.reason,
            "allow_outside_workspace": self.allow_outside_workspace,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PendingApproval:
        return cls(
            tool_call_id=str(data.get("tool_call_id", "")),
            tool_name=str(data.get("tool_name", "")),
            arguments=dict(data.get("arguments", {})),
            reason=str(data.get("reason", "")),
            allow_outside_workspace=bool(data.get("allow_outside_workspace", False)),
        )


@dataclass
class SessionCheckpoint:
    """Serializable snapshot of session state for pause/resume flows."""

    history: list[dict[str, Any]] = field(default_factory=list)
    workspace_summary: str | None = None
    options: dict[str, Any] = field(default_factory=dict)
    step_index: int = 0
    pending_approval: dict[str, Any] | None = None
    queued_tool_calls: list[dict[str, Any]] = field(default_factory=list)
    status: SessionStatus = "running"

    def to_dict(self) -> dict[str, Any]:
        return {
            "history": self.history,
            "workspace_summary": self.workspace_summary,
            "options": self.options,
            "step_index": self.step_index,
            "pending_approval": self.pending_approval,
            "queued_tool_calls": self.queued_tool_calls,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SessionCheckpoint:
        return cls(
            history=list(data.get("history", [])),
            workspace_summary=data.get("workspace_summary"),
            options=dict(data.get("options", {})),
            step_index=int(data.get("step_index", 0)),
            pending_approval=dict(data["pending_approval"]) if data.get("pending_approval") else None,
            queued_tool_calls=list(data.get("queued_tool_calls", [])),
            status=data.get("status", "running"),
        )


@dataclass
class SessionResult:
    """Result payload from start/resume calls."""

    status: SessionStatus
    events: list[AgentEvent] = field(default_factory=list)
    pending_approval: PendingApproval | None = None
    final_text: str | None = None
    checkpoint: SessionCheckpoint | None = None


@dataclass
class TaskProfile:
    """Behavior profile that shapes system instructions and tool access."""

    name: str
    description: str
    system_prompt: str
    enabled_tools: list[str]
    explore_workspace: bool = False
    allow_edits: bool = False
    output_mode: Literal["text", "code", "review", "plan"] = "text"
    temperature: float | None = None
