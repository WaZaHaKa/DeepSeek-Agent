#!/usr/bin/env bash
# scripts/install-deps.sh — Install project dependencies into the active venv.
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ -z "${VIRTUAL_ENV:-}" ]; then
    if [ -d "$PROJECT_DIR/.venv" ]; then
        # shellcheck disable=SC1091
        source "$PROJECT_DIR/.venv/bin/activate"
    else
        echo "No virtual environment found. Run scripts/setup-wsl.sh first."
        exit 1
    fi
fi

echo "Installing Python dependencies..."
pip install --upgrade pip
pip install -e "$PROJECT_DIR[dev]"

if command -v node &>/dev/null && [ -f "$PROJECT_DIR/package.json" ]; then
    echo "Installing Node.js dependencies..."
    cd "$PROJECT_DIR" && npm install
fi

echo "Done."
