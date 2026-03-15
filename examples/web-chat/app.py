"""Streamlit-based web chat interface backed by the shared agent runtime."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import streamlit as st

from src.agent.runtime import AgentSession, SessionOptions
from src.agent.types import PendingApproval, SessionCheckpoint, SessionResult
from src.api_client.client import DeepSeekClient
from src.api_client.exceptions import DeepSeekError
from src.api_client.models import ChatMessage
from src.utils.config import DeepSeekConfig, load_config

st.set_page_config(page_title="DeepSeek Agent", page_icon=":desktop_computer:", layout="wide")
st.title("DeepSeek Agent")

config = load_config()

with st.sidebar:
    st.header("Settings")
    api_key = st.text_input("API Key", type="password", value=config.api_key, help="Your DeepSeek API key")
    model = st.selectbox("Model", ["deepseek-chat", "deepseek-coder", "deepseek-reasoner"], index=0)
    profile = st.selectbox("Profile", ["agent", "generate", "explain", "review", "test"], index=0)
    plan_mode = st.checkbox("Plan mode", value=config.agent.default_mode == "plan")
    temperature = st.slider("Temperature", 0.0, 2.0, float(config.temperature), 0.1)
    max_tokens = st.slider("Max Tokens", 256, 8192, int(config.max_tokens), 256)
    workspace_root = st.text_input("Workspace Root", value=config.agent.workspace_root or ".")
    approval_mode = st.selectbox(
        "Approval Mode",
        ["balanced", "ask", "autonomous"],
        index=["balanced", "ask", "autonomous"].index(
            config.agent.approval_mode if config.agent.approval_mode in {"balanced", "ask", "autonomous"} else "balanced"
        ),
    )
    prompt_override = st.text_area(
        "Advanced Prompt Override",
        value=str(config.extra.get("system_prompt_override", "")),
        height=120,
    )

if "messages" not in st.session_state:
    st.session_state.messages = []
if "agent_history" not in st.session_state:
    st.session_state.agent_history = []
if "pending_checkpoint" not in st.session_state:
    st.session_state.pending_checkpoint = None
if "pending_message_index" not in st.session_state:
    st.session_state.pending_message_index = None
if "pending_config" not in st.session_state:
    st.session_state.pending_config = None

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])


def _build_config_snapshot() -> dict[str, Any]:
    return {
        "api_key": api_key,
        "api_base": config.api_base,
        "model": model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "workspace_root": workspace_root,
        "approval_mode": approval_mode,
        "profile": profile,
        "plan_mode": plan_mode,
        "prompt_override": prompt_override.strip(),
    }


def _config_from_snapshot(snapshot: dict[str, Any]) -> DeepSeekConfig:
    restored = load_config()
    restored.api_key = str(snapshot["api_key"])
    restored.api_base = str(snapshot["api_base"])
    restored.model = str(snapshot["model"])
    restored.temperature = float(snapshot["temperature"])
    restored.max_tokens = int(snapshot["max_tokens"])
    restored.agent.workspace_root = str(snapshot["workspace_root"])
    restored.agent.approval_mode = str(snapshot["approval_mode"])
    return restored


def _render_result(result: SessionResult) -> str:
    lines: list[str] = []
    for event in result.events:
        if event.kind == "final":
            lines.append(event.message)
        elif event.kind == "error":
            lines.append(f"[error] {event.message}")
        else:
            lines.append(f"[{event.kind.replace('_', ' ')}] {event.message}")
    return "\n\n".join(line for line in lines if line)


def _apply_prompt_override(session: AgentSession, override: str) -> None:
    if override.strip():
        session.profile.system_prompt = session.profile.system_prompt + "\n\nAdvanced override:\n" + override.strip()


def _clear_pending_state() -> None:
    st.session_state.pending_checkpoint = None
    st.session_state.pending_message_index = None
    st.session_state.pending_config = None


def _store_result_state(result: SessionResult, *, snapshot: dict[str, Any], message_index: int | None = None) -> None:
    if result.checkpoint is not None:
        st.session_state.agent_history = list(result.checkpoint.history)
    if result.status == "awaiting_approval" and result.checkpoint is not None:
        st.session_state.pending_checkpoint = result.checkpoint.to_dict()
        st.session_state.pending_config = snapshot
        st.session_state.pending_message_index = message_index
    else:
        _clear_pending_state()


def _resume_pending(approved: bool) -> None:
    checkpoint_data = st.session_state.pending_checkpoint
    snapshot = st.session_state.pending_config
    message_index = st.session_state.pending_message_index
    if checkpoint_data is None or snapshot is None or message_index is None:
        return

    checkpoint = SessionCheckpoint.from_dict(dict(checkpoint_data))
    restored_config = _config_from_snapshot(dict(snapshot))
    try:
        with DeepSeekClient(api_key=restored_config.api_key, base_url=restored_config.api_base) as client:
            session = AgentSession.from_checkpoint(client, restored_config, checkpoint)
            _apply_prompt_override(session, str(snapshot.get("prompt_override", "")))
            result = session.resume(approved)
    except DeepSeekError as exc:
        st.session_state.messages[message_index]["content"] += f"\n\n[error] API Error: {exc.message}"
        _clear_pending_state()
        st.rerun()
        return

    chunk = _render_result(result)
    if chunk:
        existing = st.session_state.messages[message_index]["content"]
        st.session_state.messages[message_index]["content"] = existing + ("\n\n" if existing else "") + chunk
    _store_result_state(result, snapshot=dict(snapshot), message_index=message_index)
    st.rerun()


has_pending = st.session_state.pending_checkpoint is not None
if has_pending:
    checkpoint = SessionCheckpoint.from_dict(dict(st.session_state.pending_checkpoint))
    pending = PendingApproval.from_dict(dict(checkpoint.pending_approval or {}))
    st.info(f"Approval required for `{pending.tool_name}`: {pending.reason}")
    st.caption("This pending turn will resume with the same model and workspace settings it started with.")
    approve_col, deny_col = st.columns(2)
    if approve_col.button("Approve", key="approve-pending"):
        _resume_pending(True)
    if deny_col.button("Deny", key="deny-pending"):
        _resume_pending(False)

if prompt := st.chat_input("Ask the agent to inspect, plan, review, or change code...", disabled=has_pending):
    if not api_key:
        st.error("Please enter your DeepSeek API key in the sidebar.")
        st.stop()

    snapshot = _build_config_snapshot()
    run_config = _config_from_snapshot(snapshot)

    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    try:
        with DeepSeekClient(api_key=run_config.api_key, base_url=run_config.api_base) as client:
            session = AgentSession(
                client=client,
                config=run_config,
                options=SessionOptions(
                    profile=str(snapshot["profile"]),
                    plan_mode=bool(snapshot["plan_mode"]),
                    cwd=Path(str(snapshot["workspace_root"] or ".")),
                    approval_mode=str(snapshot["approval_mode"]),
                ),
            )
            session.history = [ChatMessage.from_dict(item) for item in st.session_state.agent_history]
            _apply_prompt_override(session, str(snapshot["prompt_override"]))
            result = session.start(prompt)
    except DeepSeekError as exc:
        st.error(f"API Error: {exc.message}")
        st.stop()

    rendered = _render_result(result)
    with st.chat_message("assistant"):
        st.markdown(rendered)
    st.session_state.messages.append({"role": "assistant", "content": rendered})
    _store_result_state(result, snapshot=snapshot, message_index=len(st.session_state.messages) - 1)

with st.sidebar:
    if st.button("Clear Chat"):
        st.session_state.messages = []
        st.session_state.agent_history = []
        _clear_pending_state()
        st.rerun()

    if st.session_state.messages:
        export = "\n\n---\n\n".join(
            f"**{m['role'].title()}:**\n\n{m['content']}" for m in st.session_state.messages
        )
        st.download_button("Export Chat", export, file_name="chat_export.md", mime="text/markdown")
