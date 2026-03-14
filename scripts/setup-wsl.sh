#!/usr/bin/env bash
# scripts/setup-wsl.sh — Comprehensive WSL environment setup for DeepSeek Coding Assistant
set -euo pipefail

# ─── Colors ──────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; BLUE='\033[0;34m'; NC='\033[0m'
info()  { echo -e "${BLUE}[INFO]${NC}  $*"; }
ok()    { echo -e "${GREEN}[OK]${NC}    $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
err()   { echo -e "${RED}[ERROR]${NC} $*" >&2; }

# ─── WSL detection ───────────────────────────────────────────────────────────
detect_wsl() {
    if grep -qiE "(microsoft|wsl)" /proc/version 2>/dev/null; then
        ok "Running inside WSL"
        if grep -qi "WSL2" /proc/version 2>/dev/null; then
            info "WSL version: 2"
        else
            info "WSL version: 1"
        fi
    else
        warn "Not running inside WSL — some steps may not apply."
    fi
}

# ─── Distro detection ───────────────────────────────────────────────────────
detect_distro() {
    if [ -f /etc/os-release ]; then
        # shellcheck disable=SC1091
        . /etc/os-release
        info "Distribution: ${PRETTY_NAME:-$ID}"
        DISTRO_ID="${ID:-unknown}"
    else
        DISTRO_ID="unknown"
        warn "Cannot detect distribution."
    fi
}

# ─── System packages ────────────────────────────────────────────────────────
install_system_packages() {
    info "Updating package lists..."
    sudo apt-get update -qq

    local pkgs=(
        build-essential curl wget git unzip jq
        python3 python3-pip python3-venv
        software-properties-common ca-certificates
        shellcheck
    )

    info "Installing system packages: ${pkgs[*]}"
    sudo apt-get install -y -qq "${pkgs[@]}"
    ok "System packages installed."
}

# ─── Python setup ────────────────────────────────────────────────────────────
setup_python() {
    local py
    py="$(command -v python3)"
    info "Python: $py ($($py --version 2>&1))"

    local venv_dir="${PROJECT_DIR:-.}/.venv"
    if [ ! -d "$venv_dir" ]; then
        info "Creating virtual environment at $venv_dir ..."
        python3 -m venv "$venv_dir"
    fi
    # shellcheck disable=SC1091
    source "$venv_dir/bin/activate"
    pip install --upgrade pip -q
    ok "Virtual environment activated."
}

# ─── Project dependencies ───────────────────────────────────────────────────
install_deps() {
    info "Installing project dependencies..."
    if [ -f "${PROJECT_DIR:-.}/pyproject.toml" ]; then
        pip install -e "${PROJECT_DIR:-.}[dev]" -q
    elif [ -f "${PROJECT_DIR:-.}/requirements.txt" ]; then
        pip install -r "${PROJECT_DIR:-.}/requirements.txt" -q
    fi
    ok "Dependencies installed."
}

# ─── Git configuration ──────────────────────────────────────────────────────
configure_git() {
    info "Configuring Git for WSL..."
    # Fix line endings.
    git config --global core.autocrlf input
    # Use Windows credential manager if available.
    local cred_manager="/mnt/c/Program Files/Git/mingw64/bin/git-credential-manager.exe"
    if [ -f "$cred_manager" ]; then
        git config --global credential.helper "$cred_manager"
        ok "Git credential manager configured."
    else
        warn "Windows Git credential manager not found; skipping."
    fi
    ok "Git configured."
}

# ─── SSH key for GitHub ─────────────────────────────────────────────────────
setup_ssh() {
    if [ ! -f "$HOME/.ssh/id_ed25519" ]; then
        info "No SSH key found. Generate one with:"
        echo "  ssh-keygen -t ed25519 -C \"your_email@example.com\""
    else
        ok "SSH key exists at ~/.ssh/id_ed25519"
    fi
}

# ─── Environment variables ──────────────────────────────────────────────────
setup_env() {
    local env_file="${PROJECT_DIR:-.}/.env"
    local example_file="${PROJECT_DIR:-.}/.env.example"
    if [ ! -f "$env_file" ] && [ -f "$example_file" ]; then
        cp "$example_file" "$env_file"
        warn "Created .env from .env.example — edit it with your API key."
    fi
}

# ─── Node.js (optional, for JS examples) ────────────────────────────────────
install_node() {
    if command -v node &>/dev/null; then
        ok "Node.js already installed: $(node --version)"
        return
    fi
    info "Installing Node.js via nvm..."
    curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.1/install.sh | bash
    export NVM_DIR="$HOME/.nvm"
    # shellcheck disable=SC1091
    [ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"
    nvm install --lts
    ok "Node.js installed: $(node --version)"
}

# ─── VS Code Remote extension hint ──────────────────────────────────────────
vscode_hint() {
    info "To connect VS Code to this WSL instance:"
    echo "  1. Install 'WSL' extension in VS Code on Windows"
    echo "  2. Open VS Code and press Ctrl+Shift+P -> 'WSL: Connect to WSL'"
    echo "  3. Open terminal in VS Code -> it connects to this environment"
}

# ─── Main ────────────────────────────────────────────────────────────────────
main() {
    echo ""
    echo "═══════════════════════════════════════════════════════════════"
    echo "  DeepSeek Coding Assistant — WSL Environment Setup"
    echo "═══════════════════════════════════════════════════════════════"
    echo ""

    PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
    export PROJECT_DIR

    detect_wsl
    detect_distro
    install_system_packages
    setup_python
    install_deps
    configure_git
    setup_ssh
    setup_env
    install_node
    vscode_hint

    echo ""
    ok "Setup complete!  Activate the venv with:  source ${PROJECT_DIR}/.venv/bin/activate"
    echo ""
}

main "$@"
