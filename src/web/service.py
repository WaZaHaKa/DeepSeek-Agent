"""Shared application service for the React web interface."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Protocol

from src.agent.runtime import AgentSession, SessionOptions
from src.agent.types import AgentEvent, SessionCheckpoint, SessionResult
from src.api_client.client import DeepSeekClient
from src.api_client.models import ChatMessage
from src.utils.config import DeepSeekConfig, load_config
from src.web.repository import RepositoryManager

ConfigLoader = Callable[[], DeepSeekConfig]


class ClientProtocol(Protocol):
    def __enter__(self) -> ClientProtocol: ...

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None: ...

    def create_chat_completion(self, request: object) -> object: ...


ClientFactory = Callable[..., ClientProtocol]


@dataclass
class WebAgentService:
    """Drive repo connection and agent turn APIs for the browser UI."""

    config_loader: ConfigLoader = load_config
    client_factory: ClientFactory = DeepSeekClient
    repository_manager: RepositoryManager | None = None

    def __post_init__(self) -> None:
        if self.repository_manager is None:
            self.repository_manager = RepositoryManager()

    def health(self) -> dict[str, object]:
        return {"status": "ok"}

    def connect_repository(self, payload: dict[str, Any]) -> dict[str, object]:
        source = str(payload.get("source", "")).strip()
        branch = str(payload.get("branch", "")).strip() or None
        if self.repository_manager is None:
            raise RuntimeError("Repository manager is not configured.")
        repository = self.repository_manager.connect(source, branch=branch)
        return {"repository": repository.to_dict()}

    def start_turn(self, payload: dict[str, Any]) -> dict[str, object]:
        prompt = str(payload.get("prompt", "")).strip()
        if not prompt:
            raise ValueError("Prompt is required.")

        runtime_config = self._build_config(payload)
        checkpoint_data = payload.get("checkpoint")
        with self.client_factory(api_key=runtime_config.api_key or None, base_url=runtime_config.api_base) as client:
            session = AgentSession(
                client=client,
                config=runtime_config,
                options=self._build_options(payload, runtime_config),
            )
            if checkpoint_data:
                checkpoint = SessionCheckpoint.from_dict(dict(checkpoint_data))
                if checkpoint.status == "awaiting_approval":
                    raise ValueError("This turn is paused for approval. Use the resume endpoint instead.")
                session.history = [ChatMessage.from_dict(item) for item in checkpoint.history]
            self._apply_prompt_override(session, str(payload.get("system_prompt_override", "")))
            result = session.start(prompt)
        return serialize_result(result)

    def resume_turn(self, payload: dict[str, Any]) -> dict[str, object]:
        checkpoint_data = payload.get("checkpoint")
        if not checkpoint_data:
            raise ValueError("A checkpoint is required to resume a paused turn.")

        approved = bool(payload.get("approved", False))
        checkpoint = SessionCheckpoint.from_dict(dict(checkpoint_data))
        runtime_config = self._build_config(payload)
        with self.client_factory(api_key=runtime_config.api_key or None, base_url=runtime_config.api_base) as client:
            session = AgentSession.from_checkpoint(client, runtime_config, checkpoint)
            self._apply_prompt_override(session, str(payload.get("system_prompt_override", "")))
            result = session.resume(approved)
        return serialize_result(result)

    def _build_config(self, payload: dict[str, Any]) -> DeepSeekConfig:
        config = self.config_loader()
        if "api_key" in payload:
            config.api_key = str(payload.get("api_key", ""))
        if payload.get("api_base"):
            config.api_base = str(payload["api_base"])
        if payload.get("model"):
            config.model = str(payload["model"])
        if payload.get("temperature") is not None:
            config.temperature = float(payload["temperature"])
        if payload.get("max_tokens") is not None:
            config.max_tokens = int(payload["max_tokens"])
        if payload.get("workspace_root"):
            config.agent.workspace_root = str(payload["workspace_root"])
        if payload.get("approval_mode"):
            config.agent.approval_mode = str(payload["approval_mode"])
        if payload.get("profile"):
            config.agent.default_profile = str(payload["profile"])
        return config

    @staticmethod
    def _build_options(payload: dict[str, Any], config: DeepSeekConfig) -> SessionOptions:
        workspace_root = str(payload.get("workspace_root") or config.agent.workspace_root or ".")
        approval_mode = str(payload.get("approval_mode") or config.agent.approval_mode)
        profile = str(payload.get("profile") or config.agent.default_profile)
        return SessionOptions(
            profile=profile,
            plan_mode=bool(payload.get("plan_mode", False)),
            cwd=Path(workspace_root),
            approval_mode=approval_mode,
        )

    @staticmethod
    def _apply_prompt_override(session: AgentSession, override: str) -> None:
        if override.strip():
            session.profile.system_prompt = session.profile.system_prompt + "\n\nAdvanced override:\n" + override.strip()


def serialize_result(result: SessionResult) -> dict[str, object]:
    return {
        "status": result.status,
        "events": [serialize_event(event) for event in result.events],
        "pending_approval": result.pending_approval.to_dict() if result.pending_approval is not None else None,
        "final_text": result.final_text,
        "checkpoint": result.checkpoint.to_dict() if result.checkpoint is not None else None,
    }


def serialize_event(event: AgentEvent) -> dict[str, object]:
    return event.to_dict()