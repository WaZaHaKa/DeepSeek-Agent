"""Local tools exposed to the shared agent runtime."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from src.agent.types import ToolResult, ToolSpec
from src.api_client.models import FunctionDefinition
from src.utils.formatting import truncate

ToolHandler = Callable[["ToolContext", dict[str, Any]], ToolResult]


@dataclass
class ToolContext:
    """Execution context for local tools."""

    workspace_root: Path
    output_limit: int = 12000
    allow_outside_workspace: bool = False

    def resolve_path(self, value: str, *, allow_missing: bool = False) -> Path:
        path = Path(value)
        if not path.is_absolute():
            path = self.workspace_root / path
        resolved = path.resolve()
        if not self.allow_outside_workspace and resolved != self.workspace_root and self.workspace_root not in resolved.parents:
            raise ValueError(f"Path is outside the workspace: {value}")
        if not allow_missing and not resolved.exists():
            raise FileNotFoundError(value)
        return resolved

    def relpath(self, path: Path) -> str:
        try:
            return str(path.relative_to(self.workspace_root))
        except ValueError:
            return str(path)


@dataclass
class RegisteredTool:
    """Tool metadata and handler pairing."""

    spec: ToolSpec
    handler: ToolHandler


class ToolRegistry:
    """Registry for local tools."""

    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}
        self._register_defaults()

    def names(self) -> list[str]:
        return list(self._tools.keys())

    def get_spec(self, name: str) -> ToolSpec:
        return self._tools[name].spec

    def function_definitions(self, enabled_names: list[str]) -> list[FunctionDefinition]:
        functions: list[FunctionDefinition] = []
        for name in enabled_names:
            tool = self._tools.get(name)
            if tool is None:
                continue
            functions.append(
                FunctionDefinition(
                    name=tool.spec.name,
                    description=tool.spec.description,
                    parameters=tool.spec.parameters,
                )
            )
        return functions

    def execute(self, name: str, context: ToolContext, arguments: dict[str, Any]) -> ToolResult:
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult(name=name, success=False, content=f"Unknown tool: {name}")
        try:
            result = tool.handler(context, arguments)
        except Exception as exc:
            return ToolResult(name=name, success=False, content=str(exc))
        if len(result.content) > context.output_limit:
            result.content = truncate(result.content, context.output_limit)
            result.truncated = True
        return result

    def _register(self, spec: ToolSpec, handler: ToolHandler) -> None:
        self._tools[spec.name] = RegisteredTool(spec=spec, handler=handler)

    def _register_defaults(self) -> None:
        self._register(
            ToolSpec(
                name="list_files",
                description="List files and folders inside the workspace.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "default": "."},
                        "max_depth": {"type": "integer", "default": 2},
                        "include_hidden": {"type": "boolean", "default": False},
                        "limit": {"type": "integer", "default": 200},
                    },
                },
                read_only=True,
            ),
            _list_files,
        )
        self._register(
            ToolSpec(
                name="read_file",
                description="Read a text file from the workspace, optionally by line range.",
                parameters={
                    "type": "object",
                    "required": ["path"],
                    "properties": {
                        "path": {"type": "string"},
                        "start_line": {"type": "integer"},
                        "end_line": {"type": "integer"},
                    },
                },
                read_only=True,
            ),
            _read_file,
        )
        self._register(
            ToolSpec(
                name="search_text",
                description="Search for text in workspace files.",
                parameters={
                    "type": "object",
                    "required": ["query"],
                    "properties": {
                        "query": {"type": "string"},
                        "path": {"type": "string", "default": "."},
                        "case_sensitive": {"type": "boolean", "default": False},
                        "limit": {"type": "integer", "default": 50},
                    },
                },
                read_only=True,
            ),
            _search_text,
        )
        self._register(
            ToolSpec(
                name="run_shell",
                description="Run a local shell command for inspection or verification.",
                parameters={
                    "type": "object",
                    "required": ["command"],
                    "properties": {
                        "command": {"type": "string"},
                        "cwd": {"type": "string", "default": "."},
                        "timeout_seconds": {"type": "integer", "default": 30},
                    },
                },
                uses_shell=True,
            ),
            _run_shell,
        )
        self._register(
            ToolSpec(
                name="apply_patch",
                description="Apply search-and-replace edits or create a file inside the workspace.",
                parameters={
                    "type": "object",
                    "required": ["path"],
                    "properties": {
                        "path": {"type": "string"},
                        "create_if_missing": {"type": "boolean", "default": False},
                        "overwrite": {"type": "boolean", "default": False},
                        "edits": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "required": ["new_text"],
                                "properties": {
                                    "old_text": {"type": "string", "default": ""},
                                    "new_text": {"type": "string"},
                                    "replace_all": {"type": "boolean", "default": False},
                                },
                            },
                        },
                    },
                },
                destructive=True,
            ),
            _apply_patch,
        )
        self._register(
            ToolSpec(
                name="git_inspect",
                description="Inspect git state without mutating it.",
                parameters={
                    "type": "object",
                    "properties": {
                        "command": {
                            "type": "string",
                            "enum": ["status", "diff", "log", "branch"],
                            "default": "status",
                        },
                        "limit": {"type": "integer", "default": 20},
                    },
                },
                read_only=True,
            ),
            _git_inspect,
        )


def _list_files(context: ToolContext, arguments: dict[str, Any]) -> ToolResult:
    target = context.resolve_path(str(arguments.get("path", ".")))
    max_depth = int(arguments.get("max_depth", 2))
    include_hidden = bool(arguments.get("include_hidden", False))
    limit = int(arguments.get("limit", 200))
    entries: list[str] = []
    base_depth = len(target.parts)
    for path in sorted(target.rglob("*")):
        rel_depth = len(path.parts) - base_depth
        if rel_depth > max_depth:
            continue
        rel_name = context.relpath(path)
        if not include_hidden and any(part.startswith(".") for part in Path(rel_name).parts):
            continue
        suffix = "/" if path.is_dir() else ""
        entries.append(rel_name + suffix)
        if len(entries) >= limit:
            break
    return ToolResult(name="list_files", content="\n".join(entries) or "(no files)")


def _read_file(context: ToolContext, arguments: dict[str, Any]) -> ToolResult:
    path = context.resolve_path(str(arguments["path"]))
    start_line = arguments.get("start_line")
    end_line = arguments.get("end_line")
    content = path.read_text(encoding="utf-8")
    if start_line is None and end_line is None:
        return ToolResult(name="read_file", content=content, metadata={"path": context.relpath(path)})

    lines = content.splitlines()
    start_index = max(0, int(start_line or 1) - 1)
    end_index = min(len(lines), int(end_line or len(lines)))
    excerpt = "\n".join(lines[start_index:end_index])
    return ToolResult(
        name="read_file",
        content=excerpt,
        metadata={"path": context.relpath(path), "start_line": start_index + 1, "end_line": end_index},
    )


def _search_text(context: ToolContext, arguments: dict[str, Any]) -> ToolResult:
    query = str(arguments["query"])
    target = context.resolve_path(str(arguments.get("path", ".")))
    case_sensitive = bool(arguments.get("case_sensitive", False))
    limit = int(arguments.get("limit", 50))
    hits: list[str] = []

    rg_path = shutil.which("rg")
    if rg_path:
        cmd = [rg_path, "--line-number", "--color", "never"]
        if not case_sensitive:
            cmd.append("-i")
        cmd.extend(["--glob", "!dist/**", "--glob", "!build/**", query, str(target)])
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        output = proc.stdout.strip()
        if output:
            hits = output.splitlines()[:limit]
            return ToolResult(name="search_text", content="\n".join(hits))

    needle = query if case_sensitive else query.lower()
    for path in target.rglob("*"):
        if not path.is_file():
            continue
        if any(part in {"dist", "build", "__pycache__"} for part in path.parts):
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        for idx, line in enumerate(lines, 1):
            haystack = line if case_sensitive else line.lower()
            if needle in haystack:
                hits.append(f"{context.relpath(path)}:{idx}:{line.strip()}")
                if len(hits) >= limit:
                    return ToolResult(name="search_text", content="\n".join(hits))
    return ToolResult(name="search_text", content="\n".join(hits) or "(no matches)")


def _run_shell(context: ToolContext, arguments: dict[str, Any]) -> ToolResult:
    command = str(arguments["command"])
    cwd = context.resolve_path(str(arguments.get("cwd", ".")))
    timeout_seconds = int(arguments.get("timeout_seconds", 30))
    proc = subprocess.run(
        command,
        shell=True,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        check=False,
    )
    stdout = proc.stdout.strip()
    stderr = proc.stderr.strip()
    payload = {
        "command": command,
        "cwd": context.relpath(cwd),
        "returncode": proc.returncode,
        "stdout": stdout,
        "stderr": stderr,
    }
    return ToolResult(name="run_shell", content=json.dumps(payload, ensure_ascii=True), success=proc.returncode == 0)


def _apply_patch(context: ToolContext, arguments: dict[str, Any]) -> ToolResult:
    path = context.resolve_path(str(arguments["path"]), allow_missing=True)
    edits = list(arguments.get("edits", []))
    create_if_missing = bool(arguments.get("create_if_missing", False))
    overwrite = bool(arguments.get("overwrite", False))

    if not path.exists():
        if not create_if_missing:
            raise FileNotFoundError(str(path))
        content = ""
    else:
        content = path.read_text(encoding="utf-8")

    if overwrite:
        if not edits:
            raise ValueError("overwrite=true requires at least one edit with new_text.")
        content = str(edits[0].get("new_text", ""))
    else:
        for edit in edits:
            old_text = str(edit.get("old_text", ""))
            new_text = str(edit["new_text"])
            replace_all = bool(edit.get("replace_all", False))
            if old_text:
                if old_text not in content:
                    raise ValueError("Patch old_text was not found in the target file.")
                if replace_all:
                    content = content.replace(old_text, new_text)
                else:
                    content = content.replace(old_text, new_text, 1)
            else:
                content += new_text

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return ToolResult(name="apply_patch", content=f"Patched {context.relpath(path)}", metadata={"path": context.relpath(path)})


def _git_inspect(context: ToolContext, arguments: dict[str, Any]) -> ToolResult:
    command = str(arguments.get("command", "status"))
    limit = int(arguments.get("limit", 20))
    safe_root = str(context.workspace_root)
    command_map = {
        "status": ["git", "-c", f"safe.directory={safe_root}", "status", "--short"],
        "diff": ["git", "-c", f"safe.directory={safe_root}", "diff", "--stat"],
        "log": ["git", "-c", f"safe.directory={safe_root}", "log", "--oneline", f"-n{limit}"],
        "branch": ["git", "-c", f"safe.directory={safe_root}", "branch", "--show-current"],
    }
    proc = subprocess.run(
        command_map.get(command, command_map["status"]),
        cwd=str(context.workspace_root),
        capture_output=True,
        text=True,
        check=False,
    )
    content = proc.stdout.strip() or proc.stderr.strip() or "(no output)"
    return ToolResult(name="git_inspect", content=content, success=proc.returncode == 0)

