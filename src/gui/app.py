"""DeepSeek Agent desktop GUI powered by pywebview + HTML/CSS/JS."""

from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Any

import webview  # type: ignore[import-untyped]

from src.agent.runtime import AgentSession, SessionOptions
from src.api_client.client import DeepSeekClient
from src.api_client.exceptions import DeepSeekError
from src.api_client.models import ChatMessage
from src.utils.config import DeepSeekConfig, load_config, save_config
from src.utils.tokens import estimate_tokens


class ChatAPI:
    """API exposed to the frontend via ``window.pywebview.api``."""

    def __init__(self) -> None:
        self.config = load_config()
        self.prompt_override = str(self.config.extra.get("system_prompt_override", ""))
        self.session_history: list[ChatMessage] = []
        self.visible_history: list[tuple[str, str]] = []
        self._streaming = False
        self._cancel = threading.Event()
        self._window: webview.Window | None = None
        self._total_tokens = 0
        self._approval_event = threading.Event()
        self._approval_result = False

    # ── Chat ─────────────────────────────────────────────────

    def send_message(self, text: str, profile: str = "agent") -> None:
        """Receive a user message and start the agent turn in a background thread."""
        text = text.strip()
        if not text or self._streaming:
            return

        is_local = "localhost" in self.config.api_base or "127.0.0.1" in self.config.api_base
        if not self.config.api_key and not is_local:
            self._eval_js('onStreamError("API key not configured. Open Settings to add your key.")')
            return

        self.visible_history.append(("You", text))
        self._streaming = True
        self._cancel.clear()

        thread = threading.Thread(
            target=self._agent_worker,
            args=(text, profile),
            daemon=True,
        )
        thread.start()

    def stop_stream(self) -> None:
        """Cancel the current streaming response."""
        self._cancel.set()

    def resolve_approval(self, approved: bool) -> None:
        """Resolve a pending tool-approval dialog."""
        self._approval_result = approved
        self._approval_event.set()

    # ── Settings ─────────────────────────────────────────────

    def get_settings(self) -> dict[str, Any]:
        """Return current configuration for the settings panel."""
        return {
            "api_key": self.config.api_key,
            "api_base": self.config.api_base,
            "model": self.config.model,
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
            "workspace_root": self.config.agent.workspace_root,
            "approval_mode": self.config.agent.approval_mode,
            "system_prompt": self.prompt_override,
            "default_profile": self.config.agent.default_profile,
        }

    def save_settings(self, settings: dict[str, Any]) -> dict[str, Any]:
        """Apply and persist settings."""
        try:
            self.config.api_key = str(settings.get("api_key", self.config.api_key)).strip()
            self.config.api_base = str(settings.get("api_base", self.config.api_base)).strip()
            self.config.model = str(settings.get("model", self.config.model)).strip()
            self.config.temperature = float(settings.get("temperature", self.config.temperature))
            self.config.max_tokens = int(settings.get("max_tokens", self.config.max_tokens))
            self.config.agent.workspace_root = str(settings.get("workspace_root", "")).strip()
            self.config.agent.approval_mode = str(settings.get("approval_mode", "balanced")).strip()
            self.prompt_override = str(settings.get("system_prompt", "")).strip()
            self.config.extra["system_prompt_override"] = self.prompt_override
            save_config(self.config)
            return {"success": True}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    # ── Chat management ──────────────────────────────────────

    def clear_chat(self) -> None:
        """Reset conversation state."""
        self.session_history.clear()
        self.visible_history.clear()
        self._total_tokens = 0

    def export_chat(self) -> str:
        """Return the conversation as Markdown."""
        if not self.visible_history:
            return ""
        parts = [f"**{role}:**\n\n{content}\n" for role, content in self.visible_history]
        return "\n---\n\n".join(parts)

    # ── Agent worker ─────────────────────────────────────────

    def _agent_worker(self, prompt: str, profile: str) -> None:
        """Run a full agent turn in a background thread."""
        try:
            # Use a placeholder key for local providers (Ollama, LM Studio)
            api_key = self.config.api_key or "ollama"
            with DeepSeekClient(
                api_key=api_key,
                base_url=self.config.api_base,
            ) as client:
                session = AgentSession(
                    client=client,
                    config=self.config,
                    options=SessionOptions(
                        profile=profile,
                        plan_mode=False,
                        cwd=Path(self.config.agent.workspace_root or "."),
                        approval_mode=self.config.agent.approval_mode,
                    ),
                    approval_handler=self._handle_approval,
                )
                session.history = list(self.session_history)

                if self.prompt_override.strip():
                    session.profile.system_prompt = (
                        session.profile.system_prompt
                        + "\n\nAdvanced override:\n"
                        + self.prompt_override.strip()
                    )

                final_message = ""
                for event in session.run(prompt):
                    if self._cancel.is_set():
                        self._eval_js("onStreamCancelled()")
                        break

                    if event.kind == "final":
                        final_message = event.message
                        escaped = self._escape_js(event.message)
                        self._eval_js(f"handleEvent('final', `{escaped}`)")
                    elif event.kind == "error":
                        escaped = self._escape_js(event.message)
                        self._eval_js(f"handleEvent('error', `{escaped}`)")
                    else:
                        escaped = self._escape_js(event.message)
                        kind_escaped = self._escape_js(event.kind)
                        self._eval_js(f"handleEvent('{kind_escaped}', `{escaped}`)")

                self.session_history = list(session.history)
                if final_message:
                    self.visible_history.append(("Assistant", final_message))
                    self._total_tokens += estimate_tokens(final_message)

        except DeepSeekError as exc:
            escaped = self._escape_js(exc.message)
            self._eval_js(f"onStreamError(`{escaped}`)")
        except Exception as exc:
            escaped = self._escape_js(str(exc))
            self._eval_js(f"onStreamError(`{escaped}`)")
        finally:
            self._streaming = False
            self._eval_js(f"finishResponse({self._total_tokens})")

    def _handle_approval(self, tool_name: str, reason: str) -> bool:
        """Show approval dialog and block until user responds."""
        self._approval_event.clear()
        self._approval_result = False
        escaped_name = self._escape_js(tool_name)
        escaped_reason = self._escape_js(reason)
        self._eval_js(f"showApproval(`{escaped_name}`, `{escaped_reason}`)")
        self._approval_event.wait()
        return self._approval_result

    # ── Helpers ──────────────────────────────────────────────

    def _eval_js(self, code: str) -> None:
        """Safely evaluate JavaScript in the webview window."""
        if self._window:
            try:
                self._window.evaluate_js(code)
            except Exception:
                pass  # Window may be closing

    @staticmethod
    def _escape_js(text: str) -> str:
        """Escape text for embedding in a JS template literal."""
        return (
            text.replace("\\", "\\\\")
            .replace("`", "\\`")
            .replace("$", "\\$")
            .replace("\r", "")
        )


def _resolve_frontend_dir() -> Path:
    """Locate the frontend directory in both dev and PyInstaller modes."""
    if getattr(sys, "frozen", False):
        # Running as a PyInstaller bundle
        base = Path(sys._MEIPASS)  # type: ignore[attr-defined]
    else:
        base = Path(__file__).parent
    return base / "frontend"


def main() -> None:
    """Launch the DeepSeek Agent desktop application."""
    api = ChatAPI()
    frontend_dir = _resolve_frontend_dir()
    html_path = frontend_dir / "index.html"

    window = webview.create_window(
        "DeepSeek Agent",
        url=str(html_path),
        js_api=api,
        width=1100,
        height=780,
        min_size=(720, 520),
        background_color="#0d1117",
        text_select=True,
    )
    api._window = window
    webview.start(debug=False)


if __name__ == "__main__":
    main()
