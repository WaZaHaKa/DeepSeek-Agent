# API Reference

## Agent Runtime

### `AgentSession`

Shared runtime for CLI, desktop GUI, and web workflows.

```python
from pathlib import Path

from src.agent.runtime import AgentSession, SessionOptions
from src.api_client.client import DeepSeekClient
from src.utils.config import load_config

config = load_config()
with DeepSeekClient(api_key=config.api_key, base_url=config.api_base) as client:
    session = AgentSession(
        client=client,
        config=config,
        options=SessionOptions(profile="agent", cwd=Path("."), approval_mode="balanced"),
    )
    result = session.start("Inspect the repo and plan the next refactor")
    if result.status == "awaiting_approval":
        result = session.resume(True)
```

### `start(prompt)` / `resume(approved)` / `run(prompt)`

- `start(prompt)`: begins a turn and returns a `SessionResult`
- `resume(approved)`: continues a paused turn after an approval decision
- `run(prompt)`: synchronous convenience wrapper that auto-drives approval callbacks for CLI and desktop flows

### `SessionOptions`

| Field | Type | Default |
|-------|------|---------|
| `profile` | `str` | `"agent"` |
| `plan_mode` | `bool` | `False` |
| `cwd` | `Path | None` | `None` |
| `approval_mode` | `"balanced" | "ask" | "autonomous"` | `"balanced"` |
| `max_steps` | `int` | `8` |

### `SessionResult` / `SessionCheckpoint` / `PendingApproval`

- `SessionResult`: status, emitted events, optional final text, optional pending approval, and the latest checkpoint
- `SessionCheckpoint`: serializable session snapshot for pause/resume flows
- `PendingApproval`: tool name, arguments, reason, and tool-call id for a paused approval step

### `AgentEvent`

Events emitted by the runtime:

- `status`
- `tool_call`
- `tool_result`
- `approval_required`
- `approval_decision`
- `final`
- `error`

## Profiles

Profiles live in `src/agent/profiles.py`.

- `agent`: repo-aware coding agent with edits and shell verification
- `plan`: inspection-only planning output wrapped in `<proposed_plan>` tags
- `review`: findings-first code review behavior
- `generate`: code-only generation
- `explain`: concise explanation mode
- `test`: test generation mode

## Tools

Tools are registered in `src/agent/tools.py`.

| Tool | Purpose |
|------|---------|
| `list_files` | Enumerate files and folders in the workspace |
| `read_file` | Read a file, optionally by line range |
| `search_text` | Search for text in workspace files |
| `run_shell` | Run local inspection or verification commands |
| `apply_patch` | Apply search/replace edits or create files |
| `git_inspect` | Read-only git inspection |

## Approval Policy

`ApprovalPolicy` classifies tool calls into:

- auto-allowed read-only actions
- risky actions that need confirmation
- blocked or denied actions

Balanced mode is the default. Ask mode confirms all mutating actions. Autonomous mode still confirms destructive or networked commands. Both the Streamlit example and the React web interface pause on risky actions and resume the same turn after an explicit Approve or Deny action.

## Web Service

The React web interface is served by the lightweight HTTP layer in `src/web/`.

### `serve_react_app(host, port, repos_root=None, static_dir=None)`

Starts the local HTTP server that serves the React UI and JSON APIs.

### `WebAgentService`

Stateless wrapper around the shared runtime for browser requests.

- `connect_repository(payload)`: opens a local git repository or clones a GitHub repository into the managed repos root
- `start_turn(payload)`: starts a new agent turn, optionally continuing from a completed checkpoint history
- `resume_turn(payload)`: resumes a paused approval boundary from a serialized checkpoint

### `RepositoryManager`

Repository helper used by the browser UI.

- local git repos are opened in place
- GitHub repository URLs are cloned into `~/.deepseek/repositories/` by default
- cloned repos are returned as workspace roots so the existing agent tool suite can inspect and edit them safely

## CLI

### `deepseek agent`

```bash
deepseek agent "Inspect this repo and fix the bug" --cwd .
deepseek agent "Plan a docs cleanup" --plan --profile review
```

### `deepseek web`

```bash
deepseek web --host 127.0.0.1 --port 8000
deepseek web --repos-root D:\repos
```

### Legacy Commands

```bash
deepseek generate "Create a FastAPI endpoint" -l python
deepseek explain src/agent/runtime.py
deepseek test src/utils/config.py -o tests/unit/test_config_gen.py
deepseek review src/cli_tools/main.py
```

## Configuration

`DeepSeekConfig` now includes nested `AgentSettings`.

```python
from src.utils.config import load_config

config = load_config()
print(config.agent.approval_mode)
print(config.agent.enabled_tools)
```