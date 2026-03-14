"""DeepSeek Code Chat — Tkinter desktop GUI.

Launch directly:
    python -m src.gui.app

Or via entry point:
    deepseek-gui
"""

from __future__ import annotations

import re
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Any

from src.api_client.client import DeepSeekClient
from src.api_client.exceptions import DeepSeekError
from src.api_client.models import ChatCompletionRequest, ChatMessage
from src.utils.config import DeepSeekConfig, load_config, save_config

_FONT_MAIN = ("Segoe UI", 11)
_FONT_MONO = ("Consolas", 11)
_FONT_SMALL = ("Segoe UI", 9)

_DEFAULT_SYSTEM_PROMPT = (
    "You are an expert programmer. Write clean, well-documented code. "
    "When showing code, use fenced code blocks with the language specified."
)


class DeepSeekGUI:
    """Main application window."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("DeepSeek Code Chat")
        self.root.geometry("960x720")
        self.root.minsize(640, 480)

        self.config = load_config()
        self.system_prompt = _DEFAULT_SYSTEM_PROMPT
        self.history: list[dict[str, str]] = []
        self._streaming = False

        self._build_menu()
        self._build_ui()
        self._configure_tags()

        if not self.config.api_key:
            self.root.after(300, self._show_settings)

    # ── Menu ─────────────────────────────────────────────────────────────

    def _build_menu(self) -> None:
        menubar = tk.Menu(self.root)

        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Export Chat...", command=self._export_chat)
        file_menu.add_command(label="Clear Chat", command=self._clear_chat)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.root.quit)
        menubar.add_cascade(label="File", menu=file_menu)

        settings_menu = tk.Menu(menubar, tearoff=0)
        settings_menu.add_command(label="Settings...", command=self._show_settings)
        menubar.add_cascade(label="Settings", menu=settings_menu)

        self.root.config(menu=menubar)

    # ── Widgets ──────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        # Status bar at top
        status_frame = tk.Frame(self.root)
        status_frame.pack(fill=tk.X, padx=8, pady=(4, 0))

        self.status_label = tk.Label(
            status_frame, text="Ready", font=_FONT_SMALL, fg="#666", anchor=tk.W
        )
        self.status_label.pack(side=tk.LEFT)

        self.model_label = tk.Label(
            status_frame,
            text=f"Model: {self.config.model}",
            font=_FONT_SMALL,
            fg="#666",
            anchor=tk.E,
        )
        self.model_label.pack(side=tk.RIGHT)

        # Chat display
        chat_frame = tk.Frame(self.root)
        chat_frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

        self.chat_display = scrolledtext.ScrolledText(
            chat_frame,
            wrap=tk.WORD,
            font=_FONT_MAIN,
            state=tk.DISABLED,
            bg="#FAFAFA",
            relief=tk.FLAT,
            padx=12,
            pady=8,
            spacing3=4,
        )
        self.chat_display.pack(fill=tk.BOTH, expand=True)

        # Input area
        input_frame = tk.Frame(self.root)
        input_frame.pack(fill=tk.X, padx=8, pady=(0, 8))

        self.input_text = tk.Text(
            input_frame,
            height=3,
            font=_FONT_MAIN,
            wrap=tk.WORD,
            relief=tk.SOLID,
            bd=1,
            padx=8,
            pady=6,
        )
        self.input_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.input_text.bind("<Return>", self._on_enter)
        self.input_text.bind("<Shift-Return>", self._on_shift_enter)
        self.input_text.focus_set()

        btn_frame = tk.Frame(input_frame)
        btn_frame.pack(side=tk.RIGHT, padx=(6, 0))

        self.send_btn = tk.Button(
            btn_frame,
            text="Send",
            font=_FONT_MAIN,
            width=8,
            command=self._send_message,
        )
        self.send_btn.pack(pady=(0, 2))

        self.stop_btn = tk.Button(
            btn_frame,
            text="Stop",
            font=_FONT_SMALL,
            width=8,
            command=self._stop_stream,
            state=tk.DISABLED,
        )
        self.stop_btn.pack()

    def _configure_tags(self) -> None:
        self.chat_display.tag_configure("user_label", font=("Segoe UI", 11, "bold"), foreground="#1a73e8")
        self.chat_display.tag_configure("assistant_label", font=("Segoe UI", 11, "bold"), foreground="#0d904f")
        self.chat_display.tag_configure("user_msg", font=_FONT_MAIN, foreground="#333")
        self.chat_display.tag_configure("assistant_msg", font=_FONT_MAIN, foreground="#222")
        self.chat_display.tag_configure(
            "code_block",
            font=_FONT_MONO,
            background="#f0f0f0",
            lmargin1=16,
            lmargin2=16,
            rmargin=16,
            spacing1=4,
            spacing3=4,
        )
        self.chat_display.tag_configure("error", foreground="#d32f2f", font=("Segoe UI", 11, "italic"))
        self.chat_display.tag_configure("separator", font=("Segoe UI", 2), foreground="#ddd")

    # ── Input handling ───────────────────────────────────────────────────

    def _on_enter(self, event: tk.Event) -> str:  # type: ignore[type-arg]
        if not event.state & 0x1:  # Shift not held
            self._send_message()
            return "break"
        return ""

    @staticmethod
    def _on_shift_enter(event: tk.Event) -> None:  # type: ignore[type-arg]
        pass  # Let default newline behavior happen

    # ── Send / stream ────────────────────────────────────────────────────

    def _send_message(self) -> None:
        text = self.input_text.get("1.0", tk.END).strip()
        if not text or self._streaming:
            return

        if not self.config.api_key:
            messagebox.showwarning("API Key Required", "Set your DeepSeek API key in Settings.")
            self._show_settings()
            return

        self.input_text.delete("1.0", tk.END)
        self.history.append({"role": "user", "content": text})
        self._append_display("\nYou\n", "user_label")
        self._append_display(text + "\n", "user_msg")
        self._append_display("\n", "separator")

        self._set_streaming(True)
        self._cancel_event = threading.Event()
        thread = threading.Thread(target=self._stream_response, daemon=True)
        thread.start()

    def _stream_response(self) -> None:
        self._current_response = ""
        try:
            messages = [ChatMessage(role="system", content=self.system_prompt)]
            for msg in self.history:
                messages.append(ChatMessage(role=msg["role"], content=msg["content"]))

            request = ChatCompletionRequest(
                messages=messages,
                model=self.config.model,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                stream=True,
            )

            self.root.after(0, self._append_display, "\nDeepSeek\n", "assistant_label")

            with DeepSeekClient(
                api_key=self.config.api_key,
                base_url=self.config.api_base,
            ) as client:
                for chunk in client.create_chat_completion_stream(request):
                    if self._cancel_event.is_set():
                        break
                    if chunk.delta_content:
                        self._current_response += chunk.delta_content
                        self.root.after(0, self._append_chunk, chunk.delta_content)

            self.root.after(0, self._finish_response)

        except DeepSeekError as exc:
            self.root.after(0, self._show_error, f"API Error: {exc.message}")
        except Exception as exc:
            self.root.after(0, self._show_error, str(exc))

    def _append_chunk(self, text: str) -> None:
        self.chat_display.configure(state=tk.NORMAL)
        self.chat_display.insert(tk.END, text, "assistant_msg")
        self.chat_display.configure(state=tk.DISABLED)
        self.chat_display.see(tk.END)

    def _finish_response(self) -> None:
        if self._current_response:
            self.history.append({"role": "assistant", "content": self._current_response})
            # Re-render the last response to apply code block formatting.
            self._apply_code_highlighting()
        self._append_display("\n", "separator")
        self._set_streaming(False)
        self.status_label.config(text="Ready")

    def _show_error(self, msg: str) -> None:
        self._append_display(f"\n{msg}\n", "error")
        self._set_streaming(False)
        self.status_label.config(text="Error")

    def _stop_stream(self) -> None:
        if hasattr(self, "_cancel_event"):
            self._cancel_event.set()

    def _set_streaming(self, active: bool) -> None:
        self._streaming = active
        self.send_btn.config(state=tk.DISABLED if active else tk.NORMAL)
        self.stop_btn.config(state=tk.NORMAL if active else tk.DISABLED)
        self.input_text.config(state=tk.DISABLED if active else tk.NORMAL)
        if active:
            self.status_label.config(text="Streaming...")
        if not active:
            self.input_text.focus_set()

    # ── Code highlighting ────────────────────────────────────────────────

    def _apply_code_highlighting(self) -> None:
        """Find code blocks in the last assistant response and apply formatting."""
        display = self.chat_display
        display.configure(state=tk.NORMAL)

        # Search backwards from end for ``` patterns in the text.
        content = display.get("1.0", tk.END)
        # Find all fenced code blocks.
        for match in re.finditer(r"```\w*\n(.*?)```", content, re.DOTALL):
            start_char = match.start()
            end_char = match.end()
            # Convert character offset to tkinter index.
            start_idx = f"1.0+{start_char}c"
            end_idx = f"1.0+{end_char}c"
            display.tag_add("code_block", start_idx, end_idx)

        display.configure(state=tk.DISABLED)

    # ── Display helpers ──────────────────────────────────────────────────

    def _append_display(self, text: str, tag: str) -> None:
        self.chat_display.configure(state=tk.NORMAL)
        self.chat_display.insert(tk.END, text, tag)
        self.chat_display.configure(state=tk.DISABLED)
        self.chat_display.see(tk.END)

    def _clear_chat(self) -> None:
        self.history.clear()
        self.chat_display.configure(state=tk.NORMAL)
        self.chat_display.delete("1.0", tk.END)
        self.chat_display.configure(state=tk.DISABLED)
        self.status_label.config(text="Chat cleared")

    def _export_chat(self) -> None:
        if not self.history:
            messagebox.showinfo("Export", "No messages to export.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".md",
            filetypes=[("Markdown", "*.md"), ("Text", "*.txt")],
            title="Export Chat",
        )
        if not path:
            return
        lines: list[str] = []
        for msg in self.history:
            role = "You" if msg["role"] == "user" else "DeepSeek"
            lines.append(f"**{role}:**\n\n{msg['content']}\n\n---\n")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        self.status_label.config(text=f"Exported to {path}")

    # ── Settings dialog ──────────────────────────────────────────────────

    def _show_settings(self) -> None:
        dialog = tk.Toplevel(self.root)
        dialog.title("Settings")
        dialog.geometry("520x420")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()

        pad = {"padx": 12, "pady": 4}

        # API Key
        tk.Label(dialog, text="API Key:", font=_FONT_MAIN).grid(row=0, column=0, sticky=tk.W, **pad)
        api_key_var = tk.StringVar(value=self.config.api_key)
        api_key_entry = tk.Entry(dialog, textvariable=api_key_var, show="*", font=_FONT_MAIN, width=40)
        api_key_entry.grid(row=0, column=1, **pad)

        # API Base
        tk.Label(dialog, text="API Base:", font=_FONT_MAIN).grid(row=1, column=0, sticky=tk.W, **pad)
        api_base_var = tk.StringVar(value=self.config.api_base)
        tk.Entry(dialog, textvariable=api_base_var, font=_FONT_MAIN, width=40).grid(row=1, column=1, **pad)

        # Model
        tk.Label(dialog, text="Model:", font=_FONT_MAIN).grid(row=2, column=0, sticky=tk.W, **pad)
        model_var = tk.StringVar(value=self.config.model)
        model_combo = ttk.Combobox(
            dialog,
            textvariable=model_var,
            values=["deepseek-chat", "deepseek-coder", "deepseek-reasoner"],
            font=_FONT_MAIN,
            width=38,
        )
        model_combo.grid(row=2, column=1, **pad)

        # Temperature
        tk.Label(dialog, text="Temperature:", font=_FONT_MAIN).grid(row=3, column=0, sticky=tk.W, **pad)
        temp_var = tk.DoubleVar(value=self.config.temperature)
        temp_frame = tk.Frame(dialog)
        temp_frame.grid(row=3, column=1, sticky=tk.W, **pad)
        temp_scale = tk.Scale(temp_frame, variable=temp_var, from_=0.0, to=2.0, resolution=0.1, orient=tk.HORIZONTAL, length=250)
        temp_scale.pack(side=tk.LEFT)
        tk.Label(temp_frame, textvariable=temp_var, font=_FONT_SMALL, width=4).pack(side=tk.LEFT)

        # Max Tokens
        tk.Label(dialog, text="Max Tokens:", font=_FONT_MAIN).grid(row=4, column=0, sticky=tk.W, **pad)
        tokens_var = tk.IntVar(value=self.config.max_tokens)
        tk.Spinbox(dialog, textvariable=tokens_var, from_=256, to=16384, increment=256, font=_FONT_MAIN, width=10).grid(
            row=4, column=1, sticky=tk.W, **pad
        )

        # System Prompt
        tk.Label(dialog, text="System Prompt:", font=_FONT_MAIN).grid(row=5, column=0, sticky=tk.NW, **pad)
        system_text = tk.Text(dialog, height=5, font=_FONT_MAIN, width=40, wrap=tk.WORD)
        system_text.grid(row=5, column=1, **pad)
        system_text.insert("1.0", self.system_prompt)

        # Buttons
        btn_frame = tk.Frame(dialog)
        btn_frame.grid(row=6, column=0, columnspan=2, pady=12)

        def _save() -> None:
            self.config.api_key = api_key_var.get().strip()
            self.config.api_base = api_base_var.get().strip()
            self.config.model = model_var.get().strip()
            self.config.temperature = temp_var.get()
            self.config.max_tokens = tokens_var.get()
            self.system_prompt = system_text.get("1.0", tk.END).strip()
            self.model_label.config(text=f"Model: {self.config.model}")
            try:
                save_config(self.config)
                self.status_label.config(text="Settings saved")
            except Exception:
                self.status_label.config(text="Settings applied (not saved to disk)")
            dialog.destroy()

        tk.Button(btn_frame, text="Save", font=_FONT_MAIN, width=10, command=_save).pack(side=tk.LEFT, padx=4)
        tk.Button(btn_frame, text="Cancel", font=_FONT_MAIN, width=10, command=dialog.destroy).pack(side=tk.LEFT, padx=4)


def main() -> None:
    root = tk.Tk()
    DeepSeekGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
