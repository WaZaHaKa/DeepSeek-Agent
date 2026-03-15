#!/usr/bin/env bash
# scripts/configure-keys.sh — Interactively set up API keys and configuration.
set -euo pipefail

CONFIG_DIR="$HOME/.deepseek"
CONFIG_FILE="$CONFIG_DIR/config.yaml"

mkdir -p "$CONFIG_DIR"

echo "═══════════════════════════════════════════════════════════════"
echo "  DeepSeek API Key Configuration"
echo "═══════════════════════════════════════════════════════════════"
echo ""

# Read existing key if present.
existing_key=""
if [ -f "$CONFIG_FILE" ]; then
    existing_key=$(grep -oP 'api_key:\s*\K\S+' "$CONFIG_FILE" 2>/dev/null || true)
fi

if [ -n "$existing_key" ] && [ "$existing_key" != "''" ]; then
    masked="${existing_key: -4}"
    echo "Current API key: ***${masked}"
    read -r -p "Replace existing key? [y/N] " replace
    if [[ ! "$replace" =~ ^[Yy]$ ]]; then
        echo "Keeping existing key."
        exit 0
    fi
fi

read -r -p "Enter your DeepSeek API key: " api_key
if [ -z "$api_key" ]; then
    echo "No key entered. Aborting."
    exit 1
fi

read -r -p "API base URL [https://api.deepseek.com]: " api_base
api_base="${api_base:-https://api.deepseek.com}"

read -r -p "Default model [deepseek-chat]: " model
model="${model:-deepseek-chat}"

cat > "$CONFIG_FILE" <<EOF
api_key: "${api_key}"
api_base: "${api_base}"
model: "${model}"
temperature: 0.7
max_tokens: 4096
log_level: INFO
EOF

chmod 600 "$CONFIG_FILE"
echo ""
echo "Configuration saved to $CONFIG_FILE (permissions: 600)"
echo ""

# Also write to shell profile for env-var-based usage.
PROFILE="$HOME/.bashrc"
if ! grep -q "DEEPSEEK_API_KEY" "$PROFILE" 2>/dev/null; then
    read -r -p "Add DEEPSEEK_API_KEY to $PROFILE? [Y/n] " add_to_profile
    if [[ ! "$add_to_profile" =~ ^[Nn]$ ]]; then
        echo "" >> "$PROFILE"
        echo "# DeepSeek API" >> "$PROFILE"
        echo "export DEEPSEEK_API_KEY=\"${api_key}\"" >> "$PROFILE"
        echo "Added to $PROFILE — run 'source $PROFILE' to load."
    fi
fi
