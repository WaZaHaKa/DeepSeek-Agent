# Getting Started

## Prerequisites

- **WSL2** with Ubuntu 22.04+ (or Debian 12+)
- **Python 3.11+**
- **Git**
- A **DeepSeek API key** from [platform.deepseek.com](https://platform.deepseek.com/)

## Installation

### Automated setup (recommended)

```bash
git clone https://github.com/your-username/deepseek-coding-assistant.git
cd deepseek-coding-assistant
bash scripts/setup-wsl.sh
```

This script will:
1. Detect your WSL distribution
2. Install system packages (Python, Git, build tools)
3. Create a Python virtual environment
4. Install project dependencies
5. Configure Git for WSL
6. Optionally install Node.js

### Manual setup

```bash
# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install the project
pip install -e ".[dev]"
```

## Configure your API key

```bash
bash scripts/configure-keys.sh
```

Or set it manually:

```bash
export DEEPSEEK_API_KEY="sk-your-key-here"
```

## Verify installation

```bash
source .venv/bin/activate
deepseek config --show
python -c "from src.api_client import DeepSeekClient; print('OK')"
```

## Next steps

- Try the [CLI tool](../README.md#4-cli): `deepseek generate "Hello world in Rust"`
- Launch the [web chat](../examples/web-chat/): `streamlit run examples/web-chat/app.py`
- Set up [VS Code + Cline](../examples/vscode-cline/README.md)
- Read the [API reference](api-reference.md)
