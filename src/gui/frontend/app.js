/* ================================================================
   DeepSeek Agent – Frontend Logic
   Handles chat UI, streaming, markdown rendering, code highlighting
   ================================================================ */

// ── State ────────────────────────────────────────────────────
let isStreaming = false;
let currentAssistantBody = null;
let rawStreamContent = "";
let renderPending = false;

// ── Marked.js Configuration ─────────────────────────────────
const renderer = new marked.Renderer();

renderer.code = function (code, language) {
    const lang = (language || "text").split(/\s/)[0];
    let highlighted;
    try {
        highlighted =
            hljs.getLanguage(lang)
                ? hljs.highlight(code, { language: lang }).value
                : hljs.highlightAuto(code).value;
    } catch {
        highlighted = escapeHtml(code);
    }

    return (
        '<div class="code-block-wrapper">' +
        '<div class="code-block-header">' +
        "<span>" + escapeHtml(lang) + "</span>" +
        '<button class="copy-btn" onclick="copyCode(this)">' +
        '<svg viewBox="0 0 24 24" width="14" height="14" stroke="currentColor" fill="none" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>' +
        " Copy</button>" +
        "</div>" +
        '<pre><code class="hljs language-' + lang + '">' + highlighted + "</code></pre>" +
        "</div>"
    );
};

marked.setOptions({
    renderer: renderer,
    breaks: true,
    gfm: true,
});

// ── DOM References ───────────────────────────────────────────
const messagesEl = document.getElementById("messages");
const welcomeEl = document.getElementById("welcome");
const userInput = document.getElementById("user-input");
const sendBtn = document.getElementById("btn-send");
const stopBtn = document.getElementById("btn-stop");
const statusModel = document.getElementById("status-model");
const statusTokens = document.getElementById("status-tokens");
const statusState = document.getElementById("status-state");
const statusDot = document.getElementById("status-dot");
const profileSelect = document.getElementById("profile-select");

// ── Auto-resize textarea ────────────────────────────────────
userInput.addEventListener("input", () => {
    userInput.style.height = "auto";
    userInput.style.height = Math.min(userInput.scrollHeight, 200) + "px";
});

// ── Key handling ────────────────────────────────────────────
userInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
    }
});

// ── Welcome hints ───────────────────────────────────────────
document.querySelectorAll(".welcome-hint").forEach((el) => {
    el.addEventListener("click", () => {
        userInput.value = el.dataset.hint;
        userInput.dispatchEvent(new Event("input"));
        userInput.focus();
    });
});

// ── Send Message ────────────────────────────────────────────
async function sendMessage() {
    const text = userInput.value.trim();
    if (!text || isStreaming) return;

    // Hide welcome
    if (welcomeEl) welcomeEl.classList.add("hidden");

    // Add user bubble
    addMessage("user", text);

    // Clear input
    userInput.value = "";
    userInput.style.height = "auto";

    // Prepare assistant bubble
    const { bodyEl } = addMessage("assistant", "");
    currentAssistantBody = bodyEl;
    rawStreamContent = "";
    currentAssistantBody.classList.add("streaming-cursor");

    setStreaming(true);

    // Call Python backend
    try {
        await window.pywebview.api.send_message(text, profileSelect.value);
    } catch (err) {
        onStreamError(err.message || String(err));
    }
}

// ── Add Message to DOM ──────────────────────────────────────
function addMessage(role, content) {
    const msg = document.createElement("div");
    msg.className = "message";

    const isUser = role === "user";
    const avatarText = isUser ? "You" : "DS";
    const roleText = isUser ? "You" : "DeepSeek";

    msg.innerHTML =
        '<div class="message-header">' +
        '<div class="message-avatar ' + role + '">' + avatarText + "</div>" +
        '<span class="message-role">' + roleText + "</span>" +
        "</div>" +
        '<div class="message-body"></div>';

    const bodyEl = msg.querySelector(".message-body");

    if (isUser) {
        bodyEl.textContent = content;
    } else if (content) {
        bodyEl.innerHTML = marked.parse(content);
    }

    messagesEl.appendChild(msg);
    scrollToBottom();

    return { msgEl: msg, bodyEl: bodyEl };
}

// ── Add event line (tool calls, status) ─────────────────────
function addEventLine(kind, message) {
    const el = document.createElement("div");
    el.className = "event-line";
    if (kind.includes("tool") || kind.includes("approval")) {
        el.classList.add("tool");
    } else if (kind === "error") {
        el.classList.add("error");
    }
    el.textContent = "[" + kind.replace(/_/g, " ") + "] " + message;
    messagesEl.appendChild(el);
    scrollToBottom();
}

// ── Streaming Callbacks (called from Python via evaluate_js) ─

function appendChunk(text) {
    rawStreamContent += text;
    if (!renderPending) {
        renderPending = true;
        requestAnimationFrame(() => {
            if (currentAssistantBody) {
                currentAssistantBody.innerHTML = marked.parse(rawStreamContent);
                scrollToBottom();
            }
            renderPending = false;
        });
    }
}

function handleEvent(kind, message) {
    if (kind === "final") {
        // Full response received
        if (currentAssistantBody) {
            currentAssistantBody.classList.remove("streaming-cursor");
            currentAssistantBody.innerHTML = marked.parse(message);
            scrollToBottom();
        }
        return;
    }
    if (kind === "error") {
        onStreamError(message);
        return;
    }
    addEventLine(kind, message);
}

function finishResponse(totalTokens) {
    if (currentAssistantBody) {
        currentAssistantBody.classList.remove("streaming-cursor");
        if (rawStreamContent) {
            currentAssistantBody.innerHTML = marked.parse(rawStreamContent);
        }
    }
    currentAssistantBody = null;
    rawStreamContent = "";
    setStreaming(false);
    statusTokens.textContent = totalTokens + " tokens";
    statusState.textContent = "Ready";
    statusDot.className = "status-dot";
}

function onStreamError(message) {
    if (currentAssistantBody) {
        currentAssistantBody.classList.remove("streaming-cursor");
        if (rawStreamContent) {
            currentAssistantBody.innerHTML = marked.parse(rawStreamContent);
        }
        const errDiv = document.createElement("div");
        errDiv.className = "error-message";
        errDiv.textContent = message;
        currentAssistantBody.appendChild(errDiv);
    }
    setStreaming(false);
    statusState.textContent = "Error";
    statusDot.className = "status-dot error";
}

function onStreamCancelled() {
    // Will be followed by finishResponse
}

// ── Approval dialog (called from Python) ────────────────────
function showApproval(toolName, reason) {
    const overlay = document.getElementById("approval-overlay");
    const details = document.getElementById("approval-details");
    details.textContent = toolName + "\n\n" + reason;
    overlay.classList.remove("hidden");
}

document.getElementById("approval-allow").addEventListener("click", async () => {
    document.getElementById("approval-overlay").classList.add("hidden");
    await window.pywebview.api.resolve_approval(true);
});

document.getElementById("approval-deny").addEventListener("click", async () => {
    document.getElementById("approval-overlay").classList.add("hidden");
    await window.pywebview.api.resolve_approval(false);
});

// ── Streaming state toggle ──────────────────────────────────
function setStreaming(active) {
    isStreaming = active;
    sendBtn.classList.toggle("hidden", active);
    stopBtn.classList.toggle("hidden", !active);
    userInput.disabled = active;
    if (active) {
        statusState.textContent = "Streaming...";
        statusDot.className = "status-dot streaming";
    } else {
        statusState.textContent = "Ready";
        statusDot.className = "status-dot";
        userInput.focus();
    }
}

// ── Stop ────────────────────────────────────────────────────
stopBtn.addEventListener("click", async () => {
    try {
        await window.pywebview.api.stop_stream();
    } catch { /* ignore */ }
});

// ── Copy Code Button ────────────────────────────────────────
function copyCode(btn) {
    const codeEl = btn.closest(".code-block-wrapper").querySelector("code");
    navigator.clipboard.writeText(codeEl.textContent).then(() => {
        const original = btn.innerHTML;
        btn.classList.add("copied");
        btn.innerHTML =
            '<svg viewBox="0 0 24 24" width="14" height="14" stroke="currentColor" fill="none" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg> Copied!';
        setTimeout(() => {
            btn.classList.remove("copied");
            btn.innerHTML = original;
        }, 2000);
    });
}

// ── Scroll ──────────────────────────────────────────────────
function scrollToBottom() {
    messagesEl.scrollTop = messagesEl.scrollHeight;
}

// ── Utilities ───────────────────────────────────────────────
function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

// ── Settings ────────────────────────────────────────────────
document.getElementById("btn-settings").addEventListener("click", openSettings);
document.getElementById("settings-close").addEventListener("click", closeSettings);
document.getElementById("settings-cancel").addEventListener("click", closeSettings);
document.getElementById("settings-save").addEventListener("click", saveSettings);

document.getElementById("setting-temperature").addEventListener("input", (e) => {
    document.getElementById("temp-value").textContent = e.target.value;
});

// ── Provider switching logic ────────────────────────────────
const providerPresets = {
    deepseek: { api_base: "https://api.deepseek.com", needsKey: true },
    ollama:   { api_base: "http://localhost:11434/v1", needsKey: false },
    custom:   { api_base: "",                          needsKey: true },
};

document.getElementById("setting-provider").addEventListener("change", (e) => {
    const preset = providerPresets[e.target.value];
    if (preset) {
        if (preset.api_base) {
            document.getElementById("setting-api-base").value = preset.api_base;
        }
        const hint = document.getElementById("api-key-hint");
        hint.textContent = preset.needsKey ? "" : "(not needed for local providers)";
    }
});

function detectProvider(apiBase) {
    if (!apiBase) return "deepseek";
    if (apiBase.includes("localhost") || apiBase.includes("127.0.0.1")) {
        if (apiBase.includes("11434")) return "ollama";
        return "custom";
    }
    if (apiBase.includes("deepseek.com")) return "deepseek";
    return "custom";
}

async function openSettings() {
    try {
        const s = await window.pywebview.api.get_settings();
        document.getElementById("setting-api-key").value = s.api_key || "";
        document.getElementById("setting-api-base").value = s.api_base || "";
        document.getElementById("setting-model-custom").value = "";

        // Set model - try select first, fall back to custom input
        const modelSelect = document.getElementById("setting-model");
        const modelCustom = document.getElementById("setting-model-custom");
        const optionExists = Array.from(modelSelect.options).some(o => o.value === s.model);
        if (optionExists) {
            modelSelect.value = s.model;
        } else {
            modelCustom.value = s.model || "";
        }

        document.getElementById("setting-temperature").value = s.temperature || 0.7;
        document.getElementById("temp-value").textContent = s.temperature || 0.7;
        document.getElementById("setting-max-tokens").value = s.max_tokens || 4096;
        document.getElementById("setting-workspace").value = s.workspace_root || "";
        document.getElementById("setting-approval").value = s.approval_mode || "balanced";
        document.getElementById("setting-system-prompt").value = s.system_prompt || "";

        // Detect and set provider
        const provider = detectProvider(s.api_base);
        document.getElementById("setting-provider").value = provider;
        const hint = document.getElementById("api-key-hint");
        hint.textContent = providerPresets[provider]?.needsKey === false ? "(not needed for local providers)" : "";
    } catch { /* use defaults */ }
    document.getElementById("settings-overlay").classList.remove("hidden");
}

function closeSettings() {
    document.getElementById("settings-overlay").classList.add("hidden");
}

async function saveSettings() {
    const customModel = document.getElementById("setting-model-custom").value.trim();
    const selectModel = document.getElementById("setting-model").value;
    const settings = {
        api_key: document.getElementById("setting-api-key").value,
        api_base: document.getElementById("setting-api-base").value,
        model: customModel || selectModel,
        temperature: parseFloat(document.getElementById("setting-temperature").value),
        max_tokens: parseInt(document.getElementById("setting-max-tokens").value, 10),
        workspace_root: document.getElementById("setting-workspace").value,
        approval_mode: document.getElementById("setting-approval").value,
        system_prompt: document.getElementById("setting-system-prompt").value,
    };
    try {
        const result = await window.pywebview.api.save_settings(settings);
        if (result.success) {
            statusModel.textContent = settings.model;
            closeSettings();
        }
    } catch (err) {
        alert("Error saving settings: " + err.message);
    }
}

// ── New Chat / Export ───────────────────────────────────────
document.getElementById("btn-new-chat").addEventListener("click", async () => {
    try {
        await window.pywebview.api.clear_chat();
    } catch { /* ignore */ }
    messagesEl.querySelectorAll(".message, .event-line").forEach((el) => el.remove());
    if (welcomeEl) welcomeEl.classList.remove("hidden");
    statusTokens.textContent = "0 tokens";
    statusState.textContent = "Ready";
    statusDot.className = "status-dot";
});

document.getElementById("btn-export").addEventListener("click", async () => {
    try {
        const markdown = await window.pywebview.api.export_chat();
        if (!markdown) return;
        const blob = new Blob([markdown], { type: "text/markdown" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = "deepseek-chat-" + new Date().toISOString().slice(0, 10) + ".md";
        a.click();
        URL.revokeObjectURL(url);
    } catch { /* ignore */ }
});

// ── Init: load settings on pywebview ready ──────────────────
window.addEventListener("pywebviewready", async () => {
    try {
        const s = await window.pywebview.api.get_settings();
        statusModel.textContent = s.model || "deepseek-chat";
        profileSelect.value = s.default_profile || "agent";
        // Only open settings if no API key AND not using a local provider
        const isLocal = s.api_base && (s.api_base.includes("localhost") || s.api_base.includes("127.0.0.1"));
        if (!s.api_key && !isLocal) {
            openSettings();
        }
    } catch { /* pywebview not available in dev */ }
});
