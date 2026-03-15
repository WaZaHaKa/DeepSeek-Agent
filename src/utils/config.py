"""Configuration management for the DeepSeek coding assistant."""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import Any

import yaml

_DEFAULT_CONFIG_DIR = Path.home() / ".deepseek"
_DEFAULT_CONFIG_FILE = _DEFAULT_CONFIG_DIR / "config.yaml"
_DEFAULT_ENABLED_TOOLS = ["list_files", "read_file", "search_text", "run_shell", "apply_patch", "git_inspect"]

_DEFAULTS: dict[str, Any] = {
    "api_key": "",
    "api_base": "https://api.deepseek.com",
    "model": "deepseek-chat",
    "temperature": 0.7,
    "max_tokens": 4096,
    "log_level": "INFO",
}

_DEFAULT_AGENT: dict[str, Any] = {
    "default_mode": "agent",
    "approval_mode": "balanced",
    "workspace_root": "",
    "enabled_tools": list(_DEFAULT_ENABLED_TOOLS),
    "progress_updates": True,
    "default_profile": "agent",
    "explore_first": True,
}


@dataclass
class AgentSettings:
    """Agent runtime settings."""

    default_mode: str = "agent"
    approval_mode: str = "balanced"
    workspace_root: str = ""
    enabled_tools: list[str] = field(default_factory=lambda: list(_DEFAULT_ENABLED_TOOLS))
    progress_updates: bool = True
    default_profile: str = "agent"
    explore_first: bool = True


@dataclass
class DeepSeekConfig:
    """Runtime configuration."""

    api_key: str = ""
    api_base: str = "https://api.deepseek.com"
    model: str = "deepseek-chat"
    temperature: float = 0.7
    max_tokens: int = 4096
    log_level: str = "INFO"
    agent: AgentSettings = field(default_factory=AgentSettings)
    extra: dict[str, Any] = field(default_factory=dict)


def load_config(path: Path | str | None = None) -> DeepSeekConfig:
    """Load configuration from YAML, environment variables, and defaults."""
    values: dict[str, Any] = dict(_DEFAULTS)
    values["agent"] = dict(_DEFAULT_AGENT)

    config_path = Path(path) if path else _DEFAULT_CONFIG_FILE
    if config_path.exists():
        with open(config_path, encoding="utf-8") as file_handle:
            file_values = yaml.safe_load(file_handle) or {}
        for key, value in file_values.items():
            if key == "agent" and isinstance(value, dict):
                values["agent"].update({inner_key: inner_value for inner_key, inner_value in value.items() if inner_value is not None})
            elif value is not None:
                values[key] = value

    env_map = {
        "DEEPSEEK_API_KEY": "api_key",
        "DEEPSEEK_API_BASE": "api_base",
        "DEEPSEEK_MODEL": "model",
        "TEMPERATURE": "temperature",
        "MAX_TOKENS": "max_tokens",
        "LOG_LEVEL": "log_level",
        "DEEPSEEK_AGENT_APPROVAL_MODE": "agent.approval_mode",
        "DEEPSEEK_AGENT_WORKSPACE_ROOT": "agent.workspace_root",
        "DEEPSEEK_AGENT_DEFAULT_MODE": "agent.default_mode",
        "DEEPSEEK_AGENT_DEFAULT_PROFILE": "agent.default_profile",
        "DEEPSEEK_AGENT_PROGRESS_UPDATES": "agent.progress_updates",
    }
    for env_var, key in env_map.items():
        env_val = os.environ.get(env_var)
        if env_val is None:
            continue
        if key in {"temperature"}:
            values[key] = float(env_val)
        elif key in {"max_tokens"}:
            values[key] = int(env_val)
        elif key == "agent.progress_updates":
            values["agent"]["progress_updates"] = _parse_bool(env_val)
        else:
            _set_nested_value(values, key, env_val)

    known_keys = set(_DEFAULTS.keys()) | {"agent"}
    extra = {k: v for k, v in values.items() if k not in known_keys}
    core = {k: v for k, v in values.items() if k in _DEFAULTS}
    agent_values = values.get("agent", {})
    return DeepSeekConfig(**core, agent=AgentSettings(**agent_values), extra=extra)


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
    data = config_to_dict(config)
    with open(config_path, "w", encoding="utf-8") as file_handle:
        yaml.safe_dump(data, file_handle, default_flow_style=False, sort_keys=False)
    return config_path


def config_to_dict(config: DeepSeekConfig) -> dict[str, Any]:
    """Return a serializable configuration dictionary."""
    data = {
        "api_key": config.api_key,
        "api_base": config.api_base,
        "model": config.model,
        "temperature": config.temperature,
        "max_tokens": config.max_tokens,
        "log_level": config.log_level,
        "agent": asdict(config.agent),
    }
    data.update(config.extra)
    return data


def update_config_value(config: DeepSeekConfig, dotted_key: str, raw_value: str) -> None:
    """Update a config field using a dotted key path."""
    target: Any = config
    parts = dotted_key.split(".")
    for part in parts[:-1]:
        if hasattr(target, part):
            target = getattr(target, part)
        else:
            config.extra[dotted_key] = raw_value
            return

    final_key = parts[-1]
    if hasattr(target, final_key):
        current = getattr(target, final_key)
        setattr(target, final_key, _coerce_value(current, raw_value))
        return

    if isinstance(target, dict):
        target[final_key] = raw_value
        return

    config.extra[dotted_key] = raw_value


def _set_nested_value(target: dict[str, Any], dotted_key: str, value: Any) -> None:
    current = target
    parts = dotted_key.split(".")
    for part in parts[:-1]:
        current = current.setdefault(part, {})
    current[parts[-1]] = value


def _coerce_value(current: Any, raw_value: str) -> Any:
    if isinstance(current, bool):
        return _parse_bool(raw_value)
    if isinstance(current, int) and not isinstance(current, bool):
        return int(raw_value)
    if isinstance(current, float):
        return float(raw_value)
    if isinstance(current, list):
        return [item.strip() for item in raw_value.split(",") if item.strip()]
    return raw_value


def _parse_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}
