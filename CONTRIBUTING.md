# Contributing

## Development Setup

```bash
git clone https://github.com/your-username/deepseek-agent.git
cd deepseek-agent
pip install -e ".[dev]"
```

## Code Style

- **Python**: Black (line length 120), Ruff, and mypy strict mode
- **Shell**: Shellcheck for `.sh` files
- **Line endings**: LF only (configured in `.gitattributes`)

## Running Checks

```bash
black --check .
ruff check .
mypy src/
python -m compileall src tests examples/web-chat
python -m pytest tests -v
```

## Pull Request Process

1. Create a feature branch from `main`
2. Make your changes with tests where possible
3. Run the checks above
4. Submit a PR with a clear description and verification notes

## Reporting Issues

Use the GitHub issue templates for bug reports and feature requests.
