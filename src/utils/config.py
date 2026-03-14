"""Configuration management for the DeepSeek coding assistant."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


_DEFAULT_CONFIG_DIR = Path.home() / ".deepseek"
_DEFAULT_CONFIG_FILE = _DEFAULT_CONFIG_DIR / "config.yaml"

_DEFAULTS: dict[str, Any] = {
    "api_key": "",
    "api_base": "https://api.deepseek.com",
    "model": "deepseek-chat",
    "temperature": 0.7,
    "max_tokens": 4096,
    "log_level": "INFO",
}


@dataclass
class DeepSeekConfig:
    """Runtime configuration."""

    api_key: str = ""
    api_base: str = "https://api.deepseek.com"
    model: str = "deepseek-chat"
    temperature: float = 0.7
    max_tokens: int = 4096
    log_level: str = "INFO"
    extra: dict[str, Any] = field(default_factory=dict)


def load_config(path: Path | str | None = None) -> DeepSeekConfig:
    """Load configuration from a YAML file, environment variables, and defaults.

    Priority (highest first): env vars > config file > defaults.
    """
    values: dict[str, Any] = dict(_DEFAULTS)

    config_path = Path(path) if path else _DEFAULT_CONFIG_FILE
    if config_path.exists():
        with open(config_path) as f:
            file_values = yaml.safe_load(f) or {}
        values.update({k: v for k, v in file_values.items() if v is not None})

    # Environment variable overrides.
    env_map = {
        "DEEPSEEK_API_KEY": "api_key",
        "DEEPSEEK_API_BASE": "api_base",
        "DEEPSEEK_MODEL": "model",
        "TEMPERATURE": "temperature",
        "MAX_TOKENS": "max_tokens",
        "LOG_LEVEL": "log_level",
    }
    for env_var, key in env_map.items():
        env_val = os.environ.get(env_var)
        if env_val is not None:
            # Cast numeric fields.
            if key == "temperature":
                values[key] = float(env_val)
            elif key == "max_tokens":
                values[key] = int(env_val)
            else:
                values[key] = env_val

    known_keys = set(_DEFAULTS.keys())
    extra = {k: v for k, v in values.items() if k not in known_keys}
    core = {k: v for k, v in values.items() if k in known_keys}
    return DeepSeekConfig(**core, extra=extra)


def get_api_key(config: DeepSeekConfig | None = None) -> str:
    """Return the API key from config or environment, raising if missing."""
    key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not key and config:
        key = config.api_key
    if not key:
        raise ValueError(
            "DeepSeek API key not found. Set the DEEPSEEK_API_KEY environment variable "
            "or add it to ~/.deepseek/config.yaml."
        )
    return key


def save_config(config: DeepSeekConfig, path: Path | str | None = None) -> Path:
    """Persist the current config to a YAML file."""
    config_path = Path(path) if path else _DEFAULT_CONFIG_FILE
    config_path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "api_key": config.api_key,
        "api_base": config.api_base,
        "model": config.model,
        "temperature": config.temperature,
        "max_tokens": config.max_tokens,
        "log_level": config.log_level,
    }
    data.update(config.extra)
    with open(config_path, "w") as f:
        yaml.safe_dump(data, f, default_flow_style=False)
    return config_path
