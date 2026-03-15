"""DeepSeek Coding Assistant CLI."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from src.agent.runtime import AgentSession, SessionOptions
from src.api_client.client import DeepSeekClient
from src.api_client.exceptions import DeepSeekError
from src.utils.config import DeepSeekConfig, config_to_dict, load_config, save_config, update_config_value
from src.utils.formatting import extract_code_blocks
from src.web.server import serve_react_app

logger = logging.getLogger(__name__)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="deepseek",
        description="DeepSeek Coding Assistant CLI",
    )
    parser.add_argument("--model", default=None, help="Model to use (default: from config)")
    parser.add_argument("--temperature", type=float, default=None)
    parser.add_argument("--max-tokens", type=int, default=None)
    parser.add_argument("-v", "--verbose", action="store_true")

    sub = parser.add_subparsers(dest="command", required=True)

    agent = sub.add_parser("agent", help="Run the shared coding agent")
    agent.add_argument("prompt", help="Task to complete")
    agent.add_argument("--plan", action="store_true", help="Inspect and return a decision-complete plan")
    agent.add_argument("--cwd", default=".", help="Workspace root for repo-aware tasks")
    agent.add_argument("--approval-mode", choices=["balanced", "ask", "autonomous"], default=None)
    agent.add_argument("--profile", choices=["agent", "generate", "explain", "review", "test"], default=None)

    web = sub.add_parser("web", help="Launch the React web interface")
    web.add_argument("--host", default="127.0.0.1", help="Bind host for the local web server")
    web.add_argument("--port", type=int, default=8000, help="Bind port for the local web server")
    web.add_argument("--repos-root", default=None, help="Directory where GitHub repositories should be cloned")
    web.add_argument("--static-dir", default=None, help="Override the directory used for static UI assets")

    gen = sub.add_parser("generate", help="Generate code from a prompt")
    gen.add_argument("prompt", help="Description of the code to generate")
    gen.add_argument("-l", "--language", default="python", help="Target language")
    gen.add_argument("-o", "--output", default=None, help="Save output to file")

    explain = sub.add_parser("explain", help="Explain code in a file")
    explain.add_argument("file", help="Path to the source file")

    test = sub.add_parser("test", help="Generate tests for a file")
    test.add_argument("file", help="Path to the source file")
    test.add_argument("-f", "--framework", default="pytest", help="Test framework")
    test.add_argument("-o", "--output", default=None, help="Save tests to file")

    review = sub.add_parser("review", help="Review code for issues")
    review.add_argument("file", help="Path to the source file")

    batch = sub.add_parser("batch", help="Process multiple prompts from a file")
    batch.add_argument("prompts_file", help="File with one prompt per line")
    batch.add_argument("-o", "--output-dir", default="output", help="Output directory")
    batch.add_argument("--profile", choices=["agent", "generate", "explain", "review", "test"], default="agent")

    cfg = sub.add_parser("config", help="Manage configuration")
    cfg.add_argument("--set", dest="set_value", nargs="*", help="Set key=value pairs")
    cfg.add_argument("--show", action="store_true", help="Show current configuration")
    cfg.add_argument("--init", action="store_true", help="Create default config file")

    return parser


def _get_client(args: argparse.Namespace, config: DeepSeekConfig) -> DeepSeekClient:
    if args.model:
        config.model = args.model
    if args.temperature is not None:
        config.temperature = args.temperature
    if args.max_tokens is not None:
        config.max_tokens = args.max_tokens
    return DeepSeekClient(
        api_key=config.api_key or None,
        base_url=config.api_base,
    )


def _approval_handler(tool_name: str, reason: str) -> bool:
    try:
        response = input(f"Approval required for {tool_name}: {reason} [y/N] ").strip().lower()
    except EOFError:
        return False
    return response in {"y", "yes"}


def _run_session(
    args: argparse.Namespace,
    config: DeepSeekConfig,
    *,
    prompt: str,
    profile: str,
    cwd: str = ".",
    plan_mode: bool = False,
    show_progress: bool = True,
) -> str:
    approval_mode = args.approval_mode if hasattr(args, "approval_mode") and args.approval_mode else config.agent.approval_mode
    with _get_client(args, config) as client:
        session = AgentSession(
            client=client,
            config=config,
            options=SessionOptions(
                profile=profile,
                plan_mode=plan_mode,
                cwd=Path(cwd),
                approval_mode=approval_mode,
            ),
            approval_handler=_approval_handler,
        )
        final_message = ""
        for event in session.run(prompt):
            if event.kind == "final":
                final_message = event.message
                print(event.message)
            elif event.kind == "error":
                logger.error(event.message)
                raise SystemExit(1)
            elif show_progress:
                label = event.kind.replace("_", " ")
                print(f"[{label}] {event.message}")
        return final_message


def cmd_agent(args: argparse.Namespace, config: DeepSeekConfig) -> None:
    profile = args.profile or config.agent.default_profile
    _run_session(
        args,
        config,
        prompt=args.prompt,
        profile=profile,
        cwd=args.cwd,
        plan_mode=args.plan,
        show_progress=config.agent.progress_updates,
    )


def cmd_web(args: argparse.Namespace, _config: DeepSeekConfig) -> None:
    serve_react_app(
        host=args.host,
        port=args.port,
        repos_root=args.repos_root,
        static_dir=args.static_dir,
    )


def cmd_generate(args: argparse.Namespace, config: DeepSeekConfig) -> None:
    prompt = (
        f"Generate clean, production-ready {args.language} code for the following task. "
        f"Return only code.\n\nTask: {args.prompt}"
    )
    result = _run_session(args, config, prompt=prompt, profile="generate", show_progress=args.verbose)
    if args.output:
        blocks = extract_code_blocks(result)
        code = blocks[0][1] if blocks else result
        Path(args.output).write_text(code.rstrip() + "\n", encoding="utf-8")
        print(f"\nSaved to {args.output}")


def cmd_explain(args: argparse.Namespace, config: DeepSeekConfig) -> None:
    prompt = (
        f"Explain the implementation in `{args.file}`. "
        "Read the file with tools first, then provide a concise, high-signal explanation."
    )
    _run_session(args, config, prompt=prompt, profile="explain", cwd=str(Path(args.file).parent or Path('.')), show_progress=args.verbose)


def cmd_test(args: argparse.Namespace, config: DeepSeekConfig) -> None:
    prompt = (
        f"Generate comprehensive {args.framework} tests for `{args.file}`. "
        "Read the target file and mirror nearby project conventions. Return only test code."
    )
    result = _run_session(args, config, prompt=prompt, profile="test", cwd=str(Path(args.file).parent or Path('.')), show_progress=args.verbose)
    if args.output:
        blocks = extract_code_blocks(result)
        code = blocks[0][1] if blocks else result
        Path(args.output).write_text(code.rstrip() + "\n", encoding="utf-8")
        print(f"\nSaved to {args.output}")


def cmd_review(args: argparse.Namespace, config: DeepSeekConfig) -> None:
    prompt = (
        f"Review `{args.file}` for bugs, regressions, security issues, and missing tests. "
        "Inspect the file first and format the answer as findings-first review notes."
    )
    _run_session(args, config, prompt=prompt, profile="review", cwd=str(Path(args.file).parent or Path('.')), show_progress=args.verbose)


def cmd_batch(args: argparse.Namespace, config: DeepSeekConfig) -> None:
    prompts = Path(args.prompts_file).read_text(encoding="utf-8").strip().splitlines()
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for i, prompt in enumerate(prompts, 1):
        prompt = prompt.strip()
        if not prompt or prompt.startswith("#"):
            continue
        print(f"[{i}/{len(prompts)}] Processing: {prompt[:60]}...")
        result = _run_session(args, config, prompt=prompt, profile=args.profile, show_progress=False)
        out_file = out_dir / f"result_{i:03d}.md"
        out_file.write_text(f"# Prompt\n\n{prompt}\n\n# Response\n\n{result}\n", encoding="utf-8")
        print(f"  -> {out_file}")
    print("Done.")


def cmd_config(args: argparse.Namespace, config: DeepSeekConfig) -> None:
    if args.init:
        path = save_config(config)
        print(f"Config file created at {path}")
        return
    if args.show:
        data = config_to_dict(config)
        if data.get("api_key"):
            api_key = str(data["api_key"])
            data["api_key"] = "***" + api_key[-4:]
        for key, value in data.items():
            print(f"{key}: {value}")
        return
    if args.set_value:
        for item in args.set_value:
            key, _, value = item.partition("=")
            update_config_value(config, key, value)
        path = save_config(config)
        print(f"Configuration saved to {path}")


_COMMANDS = {
    "agent": cmd_agent,
    "web": cmd_web,
    "generate": cmd_generate,
    "explain": cmd_explain,
    "test": cmd_test,
    "review": cmd_review,
    "batch": cmd_batch,
    "config": cmd_config,
}


def main(argv: list[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s: %(message)s",
    )

    config = load_config()

    try:
        handler = _COMMANDS[args.command]
        handler(args, config)
    except DeepSeekError as exc:
        logger.error("API error: %s", exc.message)
        sys.exit(1)
    except FileNotFoundError as exc:
        logger.error("File not found: %s", exc)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nInterrupted.")
        sys.exit(130)


if __name__ == "__main__":
    main()