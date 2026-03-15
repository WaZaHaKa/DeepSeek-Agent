"""Shared session runtime for CLI, GUI, and web agent flows."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from src.agent.approval import ApprovalMode, ApprovalPolicy
from src.agent.profiles import get_profile
from src.agent.tools import ToolContext, ToolRegistry
from src.agent.types import AgentEvent, PendingApproval, SessionCheckpoint, SessionResult, SessionStatus, TaskProfile, ToolCall
from src.api_client.client import DeepSeekClient
from src.api_client.models import ChatCompletionRequest, ChatMessage
from src.utils.config import DeepSeekConfig
from src.utils.formatting import truncate

ApprovalHandler = Callable[[str, str], bool]

_JSON_BLOCK_RE = re.compile(r"```json\s*(\{.*?\}|\[.*?\])\s*```", re.DOTALL)


@dataclass
class SessionOptions:
    """Options that shape a single agent run."""

    profile: str = "agent"
    plan_mode: bool = False
    cwd: Path | None = None
    approval_mode: ApprovalMode = "balanced"
    max_steps: int = 8

    def to_dict(self) -> dict[str, object]:
        return {
            "profile": self.profile,
            "plan_mode": self.plan_mode,
            "cwd": str(self.cwd) if self.cwd is not None else None,
            "approval_mode": self.approval_mode,
            "max_steps": self.max_steps,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> SessionOptions:
        cwd = data.get("cwd")
        return cls(
            profile=str(data.get("profile", "agent")),
            plan_mode=bool(data.get("plan_mode", False)),
            cwd=Path(str(cwd)) if cwd else None,
            approval_mode=str(data.get("approval_mode", "balanced")),
            max_steps=int(data.get("max_steps", 8)),
        )


@dataclass
class AgentSession:
    """Shared runtime that turns model responses into tool-driven agent loops."""

    client: DeepSeekClient
    config: DeepSeekConfig
    options: SessionOptions = field(default_factory=SessionOptions)
    approval_handler: ApprovalHandler | None = None
    registry: ToolRegistry = field(default_factory=ToolRegistry)

    def __post_init__(self) -> None:
        self.profile: TaskProfile = get_profile(self.options.profile, plan_mode=self.options.plan_mode)
        workspace_root = self.options.cwd or Path(self.config.agent.workspace_root or ".")
        self.workspace_root = workspace_root.resolve()
        self.context = ToolContext(workspace_root=self.workspace_root)
        self.policy = ApprovalPolicy(self.options.approval_mode, self.workspace_root)
        self.history: list[ChatMessage] = []
        self._workspace_summary: str | None = None
        self._current_step = 0
        self._queued_tool_calls: list[ToolCall] = []
        self._pending_approval: PendingApproval | None = None
        self._status: SessionStatus = "completed"

    @classmethod
    def from_checkpoint(
        cls,
        client: DeepSeekClient,
        config: DeepSeekConfig,
        checkpoint: SessionCheckpoint | dict[str, object],
        *,
        approval_handler: ApprovalHandler | None = None,
        registry: ToolRegistry | None = None,
    ) -> AgentSession:
        """Restore an agent session from a serializable checkpoint."""
        parsed = checkpoint if isinstance(checkpoint, SessionCheckpoint) else SessionCheckpoint.from_dict(dict(checkpoint))
        session = cls(
            client=client,
            config=config,
            options=SessionOptions.from_dict(parsed.options),
            approval_handler=approval_handler,
            registry=registry or ToolRegistry(),
        )
        session.history = [ChatMessage.from_dict(item) for item in parsed.history]
        session._workspace_summary = parsed.workspace_summary
        session._current_step = parsed.step_index
        session._queued_tool_calls = [ToolCall.from_dict(item) for item in parsed.queued_tool_calls]
        session._pending_approval = (
            PendingApproval.from_dict(parsed.pending_approval) if parsed.pending_approval is not None else None
        )
        session._status = parsed.status
        return session

    @property
    def status(self) -> SessionStatus:
        """Return the current session status."""
        return self._status

    def checkpoint(self) -> SessionCheckpoint:
        """Return a serializable snapshot of the current session state."""
        return SessionCheckpoint(
            history=[message.to_dict() for message in self.history],
            workspace_summary=self._workspace_summary,
            options=self.options.to_dict(),
            step_index=self._current_step,
            pending_approval=self._pending_approval.to_dict() if self._pending_approval is not None else None,
            queued_tool_calls=[call.to_dict() for call in self._queued_tool_calls],
            status=self._status,
        )

    def start(self, prompt: str) -> SessionResult:
        """Start a new turn and run until completion or an approval boundary."""
        if self._status == "awaiting_approval":
            return self._result(
                "error",
                [AgentEvent(kind="error", message="Cannot start a new turn while an approval is still pending.")],
            )

        self._reset_turn_state()
        events: list[AgentEvent] = []
        if self.profile.explore_workspace:
            events.extend(self._ensure_workspace_summary(prompt))

        self.history.append(ChatMessage(role="user", content=prompt))
        events.append(AgentEvent(kind="status", message="Thinking through the next best step."))
        return self._continue(events)

    def resume(self, approved: bool) -> SessionResult:
        """Resume a paused turn after an approval decision."""
        if self._pending_approval is None:
            return self._result(
                "error",
                [AgentEvent(kind="error", message="No approval is currently pending for this session.")],
            )

        pending = self._pending_approval
        self._pending_approval = None
        events = [
            AgentEvent(
                kind="approval_decision",
                message="Approved." if approved else "Denied.",
                data={"tool": pending.tool_name, "approved": approved},
            )
        ]

        if approved:
            self._execute_tool_call(
                ToolCall(id=pending.tool_call_id, name=pending.tool_name, arguments=pending.arguments),
                events,
                allow_outside_workspace=pending.allow_outside_workspace,
            )
        else:
            denial = "The requested action was denied by the user."
            self.history.append(
                ChatMessage(role="tool", content=denial, tool_call_id=pending.tool_call_id, name=pending.tool_name)
            )

        return self._continue(events)

    def run(self, prompt: str) -> Iterable[AgentEvent]:
        """Convenience wrapper that auto-drives approvals for synchronous surfaces."""
        result = self.start(prompt)
        for event in result.events:
            yield event

        while result.status == "awaiting_approval":
            pending = result.pending_approval
            if pending is None:
                error_event = AgentEvent(kind="error", message="Approval was required but no pending approval details were available.")
                yield error_event
                return
            if self.approval_handler is None:
                error_event = AgentEvent(kind="error", message="Approval required but no approval handler was provided.")
                yield error_event
                return
            approved = self.approval_handler(pending.tool_name, pending.reason)
            result = self.resume(approved)
            for event in result.events:
                yield event

    def run_to_completion(self, prompt: str) -> list[AgentEvent]:
        return list(self.run(prompt))

    def _reset_turn_state(self) -> None:
        self._current_step = 0
        self._queued_tool_calls = []
        self._pending_approval = None
        self._status = "running"

    def _continue(self, initial_events: list[AgentEvent]) -> SessionResult:
        events = list(initial_events)

        while True:
            if self._queued_tool_calls:
                pending_result = self._drain_tool_calls(events)
                if pending_result is not None:
                    return pending_result
                continue

            if self._current_step >= self.options.max_steps:
                events.append(
                    AgentEvent(
                        kind="error",
                        message="The agent reached the maximum number of steps before producing a final answer.",
                    )
                )
                return self._result("error", events)

            response = self.client.create_chat_completion(self._build_request())
            choice = response.choices[0] if response.choices else None
            if choice is None:
                events.append(AgentEvent(kind="error", message="The model returned no choices."))
                return self._result("error", events)

            assistant_content = choice.message.content or ""
            tool_calls = list(choice.message.tool_calls or [])
            if tool_calls:
                self.history.append(ChatMessage(role="assistant", content=assistant_content, tool_calls=tool_calls))
                if assistant_content.strip():
                    events.append(AgentEvent(kind="status", message=truncate(assistant_content.strip(), 240)))
                self._queued_tool_calls = self._normalize_tool_calls(tool_calls)
                self._current_step += 1
                continue

            envelope_calls = self._extract_envelope_calls(assistant_content, self._current_step)
            if envelope_calls:
                self.history.append(ChatMessage(role="assistant", content=assistant_content))
                self._queued_tool_calls = envelope_calls
                self._current_step += 1
                continue

            final_text = assistant_content.strip()
            self.history.append(ChatMessage(role="assistant", content=assistant_content))
            events.append(AgentEvent(kind="final", message=final_text))
            return self._result("completed", events, final_text=final_text)

    def _drain_tool_calls(self, events: list[AgentEvent]) -> SessionResult | None:
        while self._queued_tool_calls:
            call = self._queued_tool_calls.pop(0)
            pending_result = self._handle_tool_call(call, events)
            if pending_result is not None:
                return pending_result
        return None

    def _handle_tool_call(self, call: ToolCall, events: list[AgentEvent]) -> SessionResult | None:
        if call.name not in self._enabled_tool_names():
            result_text = f"Tool `{call.name}` is not enabled for the current profile."
            self.history.append(ChatMessage(role="tool", content=result_text, tool_call_id=call.id, name=call.name))
            events.append(AgentEvent(kind="tool_result", message=result_text, data={"tool": call.name, "success": False}))
            return None

        spec = self.registry.get_spec(call.name)
        decision = self.policy.evaluate(spec, call)
        if not decision.allowed:
            denial = decision.reason or "This action is blocked by policy."
            self.history.append(ChatMessage(role="tool", content=denial, tool_call_id=call.id, name=call.name))
            events.append(AgentEvent(kind="tool_result", message=denial, data={"tool": call.name, "success": False}))
            return None

        if decision.requires_confirmation:
            pending = PendingApproval(
                tool_call_id=call.id,
                tool_name=call.name,
                arguments=call.arguments,
                reason=decision.reason or f"Approval required for `{call.name}`.",
                allow_outside_workspace="outside the configured workspace" in (decision.reason or ""),
            )
            self._pending_approval = pending
            events.append(
                AgentEvent(
                    kind="approval_required",
                    message=pending.reason,
                    data={"tool": call.name, "arguments": call.arguments},
                )
            )
            return self._result("awaiting_approval", events)

        self._execute_tool_call(
            call,
            events,
            allow_outside_workspace="outside the configured workspace" in (decision.reason or ""),
        )
        return None

    def _execute_tool_call(
        self,
        call: ToolCall,
        events: list[AgentEvent],
        *,
        allow_outside_workspace: bool,
    ) -> None:
        events.append(AgentEvent(kind="tool_call", message=f"Running {call.name}", data={"tool": call.name, "arguments": call.arguments}))
        previous_outside_setting = self.context.allow_outside_workspace
        self.context.allow_outside_workspace = previous_outside_setting or allow_outside_workspace
        try:
            result = self.registry.execute(call.name, self.context, call.arguments)
        finally:
            self.context.allow_outside_workspace = previous_outside_setting
        self.history.append(
            ChatMessage(role="tool", content=result.to_model_payload(), tool_call_id=call.id, name=call.name)
        )
        events.append(
            AgentEvent(
                kind="tool_result",
                message=truncate(result.content, 500),
                data={"tool": call.name, "success": result.success, "truncated": result.truncated},
            )
        )

    def _build_request(self) -> ChatCompletionRequest:
        system_messages = [ChatMessage(role="system", content=self.profile.system_prompt)]
        if self._workspace_summary:
            system_messages.append(ChatMessage(role="system", content=self._workspace_summary))
        messages = system_messages + self.history
        tool_names = self._enabled_tool_names()
        tools = self.registry.function_definitions(tool_names)
        return ChatCompletionRequest(
            messages=messages,
            model=self.config.model,
            temperature=self.profile.temperature if self.profile.temperature is not None else self.config.temperature,
            max_tokens=self.config.max_tokens,
            tools=tools or None,
            tool_choice="auto" if tools else None,
        )

    def _enabled_tool_names(self) -> list[str]:
        configured = set(self.config.agent.enabled_tools)
        profile_enabled = set(self.profile.enabled_tools)
        if self.options.plan_mode:
            profile_enabled.discard("apply_patch")
            profile_enabled.discard("run_shell")
        return [name for name in self.registry.names() if name in configured and name in profile_enabled]

    def _ensure_workspace_summary(self, prompt: str) -> list[AgentEvent]:
        if self._workspace_summary is not None:
            return []
        events = [AgentEvent(kind="status", message="Inspecting the workspace before deciding what to do.")]
        self._workspace_summary = self._build_workspace_summary(prompt)
        events.append(AgentEvent(kind="status", message="Workspace context captured for the agent loop."))
        return events

    def _build_workspace_summary(self, prompt: str) -> str:
        relevant_paths = self._extract_paths_from_prompt(prompt)
        list_result = self.registry.execute(
            "list_files",
            self.context,
            {"path": ".", "max_depth": 2, "include_hidden": False, "limit": 120},
        )
        parts = [
            "Workspace summary:",
            f"root={self.workspace_root}",
            "top_level_entries:",
            list_result.content,
        ]
        for candidate in ("README.md", "pyproject.toml", "package.json"):
            path = self.workspace_root / candidate
            if path.exists():
                file_result = self.registry.execute("read_file", self.context, {"path": candidate})
                parts.extend([f"{candidate}:", truncate(file_result.content, 2500)])
        for rel_path in relevant_paths[:3]:
            if (self.workspace_root / rel_path).exists():
                file_result = self.registry.execute("read_file", self.context, {"path": rel_path})
                parts.extend([f"prompt_reference:{rel_path}", truncate(file_result.content, 2500)])
        return "\n".join(parts)

    def _result(self, status: SessionStatus, events: list[AgentEvent], *, final_text: str | None = None) -> SessionResult:
        self._status = status
        return SessionResult(
            status=status,
            events=list(events),
            pending_approval=self._pending_approval,
            final_text=final_text,
            checkpoint=self.checkpoint(),
        )

    @staticmethod
    def _normalize_tool_calls(raw_tool_calls: list[dict[str, object]]) -> list[ToolCall]:
        calls: list[ToolCall] = []
        for index, raw in enumerate(raw_tool_calls, 1):
            calls.append(ToolCall.from_api(raw, fallback_id=f"call_tool_{index}"))
        return calls

    @staticmethod
    def _extract_paths_from_prompt(prompt: str) -> list[str]:
        candidates = re.findall(r"[\w./\\-]+\.\w+", prompt)
        return [candidate.replace("\\", "/") for candidate in candidates]

    @staticmethod
    def _extract_envelope_calls(text: str, step: int) -> list[ToolCall]:
        if not text.strip():
            return []
        candidates = [text.strip()]
        match = _JSON_BLOCK_RE.search(text)
        if match:
            candidates.insert(0, match.group(1))

        for candidate in candidates:
            try:
                payload = json.loads(candidate)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict) and payload.get("type") == "tool_call":
                return [
                    ToolCall(
                        id=f"json_{step}_1",
                        name=str(payload.get("tool", "")),
                        arguments=dict(payload.get("arguments", {})),
                    )
                ]
            if isinstance(payload, dict) and isinstance(payload.get("tool_calls"), list):
                calls: list[ToolCall] = []
                for index, item in enumerate(payload["tool_calls"], 1):
                    if not isinstance(item, dict):
                        continue
                    calls.append(
                        ToolCall(
                            id=f"json_{step}_{index}",
                            name=str(item.get("tool", "")),
                            arguments=dict(item.get("arguments", {})),
                        )
                    )
                return calls
        return []
