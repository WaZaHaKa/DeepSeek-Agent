# VS Code + Cline with DeepSeek

## Setup

1. Install [VS Code](https://code.visualstudio.com/)
2. Install the [WSL extension](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-wsl)
3. Install the [Cline extension](https://marketplace.visualstudio.com/items?itemName=saoudrizwan.claude-dev)
4. Open VS Code connected to WSL (`Ctrl+Shift+P` -> `WSL: Connect to WSL`)
5. Copy `.vscode/settings.json` from this directory to your project

## Configuration

The `settings.json` in this directory configures Cline to use DeepSeek as the API provider.

Set your API key in VS Code settings:
- Open Settings (`Ctrl+,`)
- Search for "Cline"
- Enter your DeepSeek API key

## Custom Prompts

Use these prompts with Cline for common tasks:

### Code Generation
> Write a [language] function that [description]. Include type hints, docstrings, and error handling.

### Code Review
> Review this code for bugs, security issues, and performance problems. Suggest improvements.

### Test Generation
> Generate comprehensive pytest tests for this file. Include edge cases and mocks where needed.

### Refactoring
> Refactor this code to improve readability and maintainability. Explain each change.

## Keyboard Shortcuts

Add to `keybindings.json` for quick Cline access:

```json
[
  {
    "key": "ctrl+shift+g",
    "command": "cline.plusButtonClicked"
  }
]
```
