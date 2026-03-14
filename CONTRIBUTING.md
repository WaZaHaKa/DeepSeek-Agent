# Contributing

## Development Setup

```bash
git clone https://github.com/your-username/deepseek-coding-assistant.git
cd deepseek-coding-assistant
bash scripts/setup-wsl.sh
source .venv/bin/activate
pip install -e ".[dev]"
```

## Code Style

- **Python**: Black (line length 120), Ruff for linting, mypy strict mode
- **Shell**: Shellcheck for all `.sh` files
- **Line endings**: LF only (configured in `.gitattributes`)

## Running Tests

```bash
pytest tests/ -v --cov=src
```

## Pull Request Process

1. Create a feature branch from `main`
2. Make your changes with tests
3. Ensure all checks pass: `black --check . && ruff check . && mypy src/ && pytest`
4. Submit a PR with a clear description

## Reporting Issues

Use the GitHub issue templates for bug reports and feature requests.
