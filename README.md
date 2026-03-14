# DeepSeek Coding Assistant

A comprehensive toolkit for AI-powered software development using [DeepSeek](https://deepseek.com) models, optimized for WSL (Windows Subsystem for Linux).

## Features

- **Python API Client** — Sync and async clients with retry logic, streaming, and function calling
- **CLI Tool** — Generate code, explain files, create tests, review code, batch process prompts
- **Web Chat UI** — Streamlit-based chat interface with code highlighting and export
- **VS Code + Cline Integration** — Pre-configured settings for Cline extension with DeepSeek
- **GitHub Actions** — Automated PR review, CI/CD, and documentation deployment workflows
- **WSL-Optimized** — Setup scripts, path handling, and configuration tuned for WSL2

## Quick Start (5 minutes)

### Prerequisites

- WSL2 with Ubuntu (or Debian)
- Python 3.11+
- A [DeepSeek API key](https://platform.deepseek.com/)

### 1. Clone and setup

```bash
git clone https://github.com/your-username/deepseek-coding-assistant.git
cd deepseek-coding-assistant
bash scripts/setup-wsl.sh
```

### 2. Configure your API key

```bash
bash scripts/configure-keys.sh
# Or manually:
export DEEPSEEK_API_KEY="sk-your-key-here"
```

### 3. Start using it

```bash
# Activate the virtual environment
source .venv/bin/activate

# Generate code
deepseek generate "Create a FastAPI endpoint for user registration"

# Explain a file
deepseek explain src/api_client/client.py

# Generate tests
deepseek test src/utils/tokens.py -o tests/unit/test_tokens_gen.py

# Review code
deepseek review src/api_client/client.py

# Launch the web chat
streamlit run examples/web-chat/app.py
```

## Project Structure

```
deepseek-coding-assistant/
├── .github/workflows/     # CI, PR review, docs deployment
├── examples/
│   ├── web-chat/          # Streamlit chat interface
│   ├── vscode-cline/      # VS Code + Cline configuration
│   ├── api-integration/   # Python and JavaScript API examples
│   └── github-actions/    # Workflow templates
├── src/
│   ├── api_client/        # Sync + async DeepSeek API client
│   ├── utils/             # Token counting, config, formatting
│   └── cli_tools/         # Command-line interface
├── scripts/               # WSL setup, dependency install, key config
├── docs/                  # Guides and API reference
└── tests/                 # Unit and integration tests
```

## Integration Methods

### 1. Direct API (Python)

```python
from src.api_client import DeepSeekClient

with DeepSeekClient() as client:
    response = client.chat("Write a binary search function in Python.")
    print(response.content)
```

### 2. Streaming

```python
with DeepSeekClient() as client:
    for chunk in client.chat_stream("Explain async/await in Python."):
        if chunk.delta_content:
            print(chunk.delta_content, end="")
```

### 3. Async

```python
from src.api_client import AsyncDeepSeekClient

async with AsyncDeepSeekClient() as client:
    response = await client.chat("What is a context manager?")
    print(response.content)
```

### 4. CLI

```bash
deepseek generate "REST API with Flask" -l python -o api.py
deepseek test api.py -f pytest -o test_api.py
```

### 5. Web Chat

```bash
streamlit run examples/web-chat/app.py
```

### 6. VS Code + Cline

Copy `examples/vscode-cline/.vscode/settings.json` to your project and install the Cline extension. See `examples/vscode-cline/README.md` for details.

### 7. GitHub Actions

Add `DEEPSEEK_API_KEY` as a repository secret, then copy workflow files from `examples/github-actions/` or `.github/workflows/` into your repo.

## Configuration

Configuration is loaded with this priority: **environment variables > `~/.deepseek/config.yaml` > defaults**.

```bash
# Environment variables
export DEEPSEEK_API_KEY="sk-..."
export DEEPSEEK_MODEL="deepseek-chat"
export DEEPSEEK_API_BASE="https://api.deepseek.com"
export MAX_TOKENS=4096
export TEMPERATURE=0.7
```

Or use the CLI:

```bash
deepseek config --init             # Create default config file
deepseek config --show             # View current config
deepseek config --set model=deepseek-coder temperature=0.3
```

## Development

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run tests
pytest tests/ -v

# Lint
black --check .
ruff check .
mypy src/

# Check shell scripts
shellcheck scripts/*.sh
```

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `DEEPSEEK_API_KEY not found` | Run `scripts/configure-keys.sh` or `export DEEPSEEK_API_KEY=sk-...` |
| `ModuleNotFoundError` | Activate venv: `source .venv/bin/activate` |
| `Connection timeout` | Check network; the API base URL defaults to `https://api.deepseek.com` |
| CRLF line endings | Run `git config core.autocrlf input` and re-clone |
| Permission denied on scripts | Run `chmod +x scripts/*.sh` |

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## License

MIT License. See [LICENSE](LICENSE) for details.
