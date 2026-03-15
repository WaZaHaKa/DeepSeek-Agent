# DeepSeek Agent

A CLI-first coding agent built on DeepSeek models, with a shared runtime for terminal, desktop, and repository-aware web workflows.

## What It Does

- Shared agent runtime with profiles for `agent`, `review`, `generate`, `explain`, `test`, and `plan`
- Tool-driven workspace inspection with file listing, file reads, text search, safe git inspection, shell verification, and patch-based edits
- Approval policy for risky actions such as installs, networked commands, destructive shell usage, branch-changing git commands, and work outside the workspace root
- Explore-first behavior for repo-aware tasks so the agent grounds itself before changing code or asking follow-up questions
- CLI-first experience through `deepseek agent`, with GUI, a React web interface, and the Streamlit example using the same resumable event model
- React browser workspace that can open a local git repository or clone a GitHub repository into a managed workspace before starting agent turns
- Backward-compatible legacy commands: `generate`, `explain`, `test`, `review`, `batch`, and `config`

## Quick Start

### Prerequisites

- Python 3.10+
- A DeepSeek API key
- `git` available on your PATH if you want the web interface to clone GitHub repositories

### Install

```bash
pip install -e ".[dev]"
```

### Configure

```bash
export DEEPSEEK_API_KEY="sk-your-key-here"
deepseek config --init
```

### Run The Agent

```bash
# General coding task
deepseek agent "Inspect this repo and fix the failing tests"

# Planning mode
deepseek agent "Plan a refactor for the CLI" --plan --cwd .

# Legacy profiles still work
deepseek review src/cli_tools/main.py
deepseek explain src/agent/runtime.py
deepseek test src/utils/config.py -o tests/unit/test_config_gen.py
```

### React Web Interface

```bash
# Launch the local React UI and API server
deepseek web --host 127.0.0.1 --port 8000
```

Then open `http://127.0.0.1:8000`, connect either:

- a local git repository path such as `D:\code\my-repo`
- a GitHub repository URL such as `https://github.com/owner/repo`

The web app will clone GitHub repositories into `~/.deepseek/repositories/` by default, set that clone as the workspace root, and use the same resumable approval flow as the CLI.

### Other Interfaces

The Streamlit example is still available for lightweight testing, and the desktop GUI continues to use the shared runtime.

```bash
# Desktop GUI
deepseek-gui

# Legacy Streamlit example
streamlit run examples/web-chat/app.py
```

## Shared Agent Runtime

The shared runtime lives under `src/agent/` and introduces:

- `AgentSession` for tool-driven turns with `start()`, `resume()`, and synchronous `run()` helpers
- `TaskProfile` for behavior shaping
- `ToolRegistry` for local repo tools
- `ApprovalPolicy` for balanced autonomy and resumable approval boundaries
- `SessionOptions` for mode, profile, workspace root, and approval settings

### Profiles

- `agent`: full coding agent with edits, shell verification, and progress updates
- `plan`: inspection-only planning mode that returns `<proposed_plan>` output
- `review`: findings-first code review profile
- `generate`: code generation profile with code-only output
- `explain`: concise explanation profile
- `test`: automated test generation profile

## Web Layer

The browser interface lives under `src/web/` and adds:

- `serve_react_app()` for the local HTTP server
- `WebAgentService` for stateless start/resume APIs that reuse the shared agent runtime
- `RepositoryManager` for opening local repositories or cloning GitHub repositories into a managed root
- static React assets under `src/web/static/`

## Configuration

Configuration priority is:

1. Environment variables
2. `~/.deepseek/config.yaml`
3. Defaults

Example config:

```yaml
api_key: ""
api_base: "https://api.deepseek.com"
model: "deepseek-chat"
temperature: 0.7
max_tokens: 4096
log_level: "INFO"
agent:
  default_mode: agent
  approval_mode: balanced
  workspace_root: ""
  enabled_tools:
    - list_files
    - read_file
    - search_text
    - run_shell
    - apply_patch
    - git_inspect
  progress_updates: true
  default_profile: agent
  explore_first: true
```

Set nested keys with dotted paths:

```bash
deepseek config --set agent.approval_mode=ask agent.enabled_tools=read_file,search_text
```

## Approval Model

Balanced autonomy is the default:

- Auto-allowed: repo inspection, text search, safe git inspection, and common verification commands
- Requires approval: installs, networked commands, destructive shell commands, mutating git actions, and work outside the workspace root
- Ask mode: confirm all mutating actions
- Autonomous mode: auto-approve most local work but still confirm destructive or networked actions

## Development

```bash
pip install -e ".[dev]"
python -m pytest tests -v
python -m compileall src tests
```

## Repository Layout

```text
src/
  agent/        Shared runtime, profiles, tools, and approval policy
  api_client/   DeepSeek API client and models
  cli_tools/    CLI entrypoint and command adapters
  gui/          Desktop GUI backed by the shared agent runtime
  utils/        Config, formatting, and token helpers
  web/          React web server, repo connector, and static UI assets
examples/
  web-chat/     Legacy Streamlit UI backed by the shared agent runtime
tests/
  unit/         Unit coverage for the runtime, config, CLI, models, and web service
```