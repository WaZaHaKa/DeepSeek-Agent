"""Streamlit-based web chat interface for DeepSeek code generation.

Run with:
    streamlit run examples/web-chat/app.py
"""

from __future__ import annotations

import streamlit as st

from src.api_client.client import DeepSeekClient
from src.api_client.exceptions import DeepSeekError
from src.api_client.models import ChatMessage

st.set_page_config(page_title="DeepSeek Code Chat", page_icon="🤖", layout="wide")
st.title("DeepSeek Code Chat")

# ─── Sidebar configuration ──────────────────────────────────────────────────
with st.sidebar:
    st.header("Settings")
    api_key = st.text_input("API Key", type="password", value="", help="Your DeepSeek API key")
    model = st.selectbox("Model", ["deepseek-chat", "deepseek-coder", "deepseek-reasoner"])
    temperature = st.slider("Temperature", 0.0, 2.0, 0.7, 0.1)
    max_tokens = st.slider("Max Tokens", 256, 8192, 4096, 256)
    system_prompt = st.text_area(
        "System Prompt",
        value="You are an expert programmer. Write clean, well-documented code. "
        "When showing code, use fenced code blocks with the language specified.",
        height=120,
    )

# ─── Chat state ─────────────────────────────────────────────────────────────
if "messages" not in st.session_state:
    st.session_state.messages = []

# Render history.
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# ─── User input ─────────────────────────────────────────────────────────────
if prompt := st.chat_input("Ask me to write some code..."):
    if not api_key:
        st.error("Please enter your DeepSeek API key in the sidebar.")
        st.stop()

    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Build message list.
    messages = [ChatMessage(role="system", content=system_prompt)]
    for m in st.session_state.messages:
        messages.append(ChatMessage(role=m["role"], content=m["content"]))

    with st.chat_message("assistant"):
        placeholder = st.empty()
        full_response = ""
        try:
            client = DeepSeekClient(api_key=api_key)
            from src.api_client.models import ChatCompletionRequest

            request = ChatCompletionRequest(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                stream=True,
            )
            for chunk in client.create_chat_completion_stream(request):
                if chunk.delta_content:
                    full_response += chunk.delta_content
                    placeholder.markdown(full_response + "▌")
            placeholder.markdown(full_response)
            client.close()
        except DeepSeekError as e:
            st.error(f"API Error: {e.message}")
            st.stop()

    st.session_state.messages.append({"role": "assistant", "content": full_response})

# ─── Sidebar actions ────────────────────────────────────────────────────────
with st.sidebar:
    if st.button("Clear Chat"):
        st.session_state.messages = []
        st.rerun()

    if st.session_state.messages:
        export = "\n\n---\n\n".join(
            f"**{m['role'].title()}:**\n\n{m['content']}" for m in st.session_state.messages
        )
        st.download_button("Export Chat", export, file_name="chat_export.md", mime="text/markdown")
