"""Approval policy for tool execution."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.agent.types import ToolCall, ToolSpec

ApprovalMode = str

_READ_ONLY_COMMANDS = [
    "ls",
    "dir",
    "pwd",
    "git status",
    "git diff",
    "git log",
    "git branch --show-current",
    "type ",
    "cat ",
    "get-content",
    "get-childitem",
    "rg ",
    "findstr ",
    "pytest",
    "python -m pytest",
    "ruff check",
    "black --check",
    "mypy ",
    "npm test",
    "npm run build",
]

_DESTRUCTIVE_PATTERNS = [
    r"\brm\b",
    r"\bdel\b",
    r"\bremove-item\b",
    r"\bgit reset\b",
    r"\bgit clean\b",
    r"\bgit checkout\b",
    r"\bgit switch\b",
    r"\bgit branch\b",
    r"\bgit merge\b",
    r"\bgit rebase\b",
    r"\bgit commit\b",
    r"\bgit push\b",
]

_NETWORK_PATTERNS = [
    r"\bcurl\b",
    r"\bwget\b",
    r"\binvoke-webrequest\b",
    r"\bssh\b",
    r"\bscp\b",
    r"\bgit pull\b",
    r"\bgit fetch\b",
    r"\bpip install\b",
    r"\bpython -m pip install\b",
    r"\bnpm install\b",
    r"\bnpm add\b",
    r"\bpoetry add\b",
    r"\buv pip\b",
    r"\bdocker pull\b",
]


@dataclass
class ApprovalDecision:
    """Resolved approval decision for a tool call."""

    allowed: bool
    requires_confirmation: bool
    reason: str = ""


class ApprovalPolicy:
    """Apply balanced/autonomous/ask-before-acting rules to tool calls."""

    def __init__(self, mode: ApprovalMode, workspace_root: Path) -> None:
        self.mode = mode
        self.workspace_root = workspace_root.resolve()

    def evaluate(self, spec: ToolSpec, call: ToolCall) -> ApprovalDecision:
        outside_workspace = self._references_outside_workspace(call.arguments)

        if spec.read_only and not outside_workspace:
            return ApprovalDecision(allowed=True, requires_confirmation=False)

        if outside_workspace:
            return ApprovalDecision(
                allowed=True,
                requires_confirmation=True,
                reason="This action touches a path outside the configured workspace.",
            )

        if self.mode == "ask":
            return ApprovalDecision(
                allowed=True,
                requires_confirmation=not spec.read_only,
                reason="Manual approval mode is enabled for mutating actions.",
            )

        if spec.name == "run_shell":
            return self._evaluate_shell(call.arguments)

        if self.mode == "autonomous":
            if spec.destructive or spec.requires_network:
                return ApprovalDecision(
                    allowed=True,
                    requires_confirmation=True,
                    reason="This action is destructive or networked and still needs confirmation.",
                )
            return ApprovalDecision(allowed=True, requires_confirmation=False)

        if spec.destructive or spec.requires_network:
            return ApprovalDecision(
                allowed=True,
                requires_confirmation=True,
                reason="Balanced mode requires confirmation for risky actions.",
            )

        return ApprovalDecision(allowed=True, requires_confirmation=False)

    def _evaluate_shell(self, arguments: dict[str, Any]) -> ApprovalDecision:
        command = str(arguments.get("command", "")).strip().lower()
        if not command:
            return ApprovalDecision(allowed=False, requires_confirmation=False, reason="Shell command is empty.")

        if any(re.search(pattern, command) for pattern in _DESTRUCTIVE_PATTERNS):
            return ApprovalDecision(
                allowed=True,
                requires_confirmation=True,
                reason="The shell command looks destructive or changes git state.",
            )

        if any(re.search(pattern, command) for pattern in _NETWORK_PATTERNS):
            return ApprovalDecision(
                allowed=True,
                requires_confirmation=True,
                reason="The shell command appears to use the network or install dependencies.",
            )

        if self.mode == "autonomous":
            return ApprovalDecision(allowed=True, requires_confirmation=False)

        if any(command.startswith(prefix) for prefix in _READ_ONLY_COMMANDS):
            return ApprovalDecision(allowed=True, requires_confirmation=False)

        return ApprovalDecision(
            allowed=True,
            requires_confirmation=True,
            reason="Balanced mode only auto-allows known read-only or verification shell commands.",
        )

    def _references_outside_workspace(self, arguments: dict[str, Any]) -> bool:
        for key in ("path", "cwd"):
            value = arguments.get(key)
            if not isinstance(value, str) or not value.strip():
                continue
            candidate = Path(value)
            if not candidate.is_absolute():
                candidate = self.workspace_root / candidate
            candidate = candidate.resolve()
            if self.workspace_root == candidate:
                continue
            if self.workspace_root not in candidate.parents:
                return True
        return False
