"""DeepSeek Coding Assistant CLI.

Usage:
    deepseek generate  "Create a FastAPI endpoint for user registration"
    deepseek explain   path/to/file.py
    deepseek test      path/to/file.py
    deepseek review    path/to/file.py
    deepseek batch     prompts.txt -o output/
    deepseek config    --set api_key=sk-xxx
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from src.api_client.client import DeepSeekClient
from src.api_client.exceptions import DeepSeekError
from src.utils.config import load_config, save_config, DeepSeekConfig
from src.utils.formatting import highlight_code, extract_code_blocks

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

    # generate
    gen = sub.add_parser("generate", help="Generate code from a prompt")
    gen.add_argument("prompt", help="Description of the code to generate")
    gen.add_argument("-l", "--language", default="python", help="Target language")
    gen.add_argument("-o", "--output", default=None, help="Save output to file")

    # explain
    explain = sub.add_parser("explain", help="Explain code in a file")
    explain.add_argument("file", help="Path to the source file")

    # test
    test = sub.add_parser("test", help="Generate tests for a file")
    test.add_argument("file", help="Path to the source file")
    test.add_argument("-f", "--framework", default="pytest", help="Test framework")
    test.add_argument("-o", "--output", default=None, help="Save tests to file")

    # review
    review = sub.add_parser("review", help="Review code for issues")
    review.add_argument("file", help="Path to the source file")

    # batch
    batch = sub.add_parser("batch", help="Process multiple prompts from a file")
    batch.add_argument("prompts_file", help="File with one prompt per line")
    batch.add_argument("-o", "--output-dir", default="output", help="Output directory")

    # config
    cfg = sub.add_parser("config", help="Manage configuration")
    cfg.add_argument("--set", dest="set_value", nargs="*", help="Set key=value pairs")
    cfg.add_argument("--show", action="store_true", help="Show current configuration")
    cfg.add_argument("--init", action="store_true", help="Create default config file")

    return parser


def _get_client(args: argparse.Namespace, config: DeepSeekConfig) -> DeepSeekClient:
    return DeepSeekClient(
        api_key=config.api_key or None,
        base_url=config.api_base,
    )


def cmd_generate(args: argparse.Namespace, config: DeepSeekConfig) -> None:
    system = (
        f"You are an expert {args.language} developer. Generate clean, well-documented, "
        f"production-ready {args.language} code. Only output the code, no explanations."
    )
    with _get_client(args, config) as client:
        print(f"Generating {args.language} code...\n")
        for chunk in client.chat_stream(
            args.prompt,
            system=system,
            model=args.model or config.model,
            temperature=args.temperature if args.temperature is not None else config.temperature,
            max_tokens=args.max_tokens or config.max_tokens,
        ):
            if chunk.delta_content:
                sys.stdout.write(chunk.delta_content)
                sys.stdout.flush()
        print()

    if args.output:
        # Re-request non-streaming to capture full output for file save.
        with _get_client(args, config) as client:
            resp = client.chat(args.prompt, system=system, model=args.model or config.model)
            blocks = extract_code_blocks(resp.content)
            code = blocks[0][1] if blocks else resp.content
            Path(args.output).write_text(code + "\n")
            print(f"\nSaved to {args.output}")


def cmd_explain(args: argparse.Namespace, config: DeepSeekConfig) -> None:
    source = Path(args.file).read_text()
    prompt = f"Explain the following code in detail:\n\n```\n{source}\n```"
    system = "You are a senior developer. Explain code clearly and concisely."
    with _get_client(args, config) as client:
        for chunk in client.chat_stream(prompt, system=system, model=args.model or config.model):
            if chunk.delta_content:
                sys.stdout.write(chunk.delta_content)
                sys.stdout.flush()
    print()


def cmd_test(args: argparse.Namespace, config: DeepSeekConfig) -> None:
    source = Path(args.file).read_text()
    prompt = (
        f"Generate comprehensive {args.framework} tests for the following code. "
        f"Include edge cases and docstrings.\n\n```\n{source}\n```"
    )
    system = f"You are a testing expert. Write thorough {args.framework} tests. Output only code."
    with _get_client(args, config) as client:
        resp = client.chat(prompt, system=system, model=args.model or config.model)
        blocks = extract_code_blocks(resp.content)
        code = blocks[0][1] if blocks else resp.content
        print(highlight_code(code, "python"))
        if args.output:
            Path(args.output).write_text(code + "\n")
            print(f"\nSaved to {args.output}")


def cmd_review(args: argparse.Namespace, config: DeepSeekConfig) -> None:
    source = Path(args.file).read_text()
    prompt = (
        "Review the following code for bugs, security issues, performance problems, "
        "and style improvements. Format as a numbered list.\n\n"
        f"```\n{source}\n```"
    )
    system = "You are a senior code reviewer. Be thorough but concise."
    with _get_client(args, config) as client:
        for chunk in client.chat_stream(prompt, system=system, model=args.model or config.model):
            if chunk.delta_content:
                sys.stdout.write(chunk.delta_content)
                sys.stdout.flush()
    print()


def cmd_batch(args: argparse.Namespace, config: DeepSeekConfig) -> None:
    prompts = Path(args.prompts_file).read_text().strip().splitlines()
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with _get_client(args, config) as client:
        for i, prompt in enumerate(prompts, 1):
            prompt = prompt.strip()
            if not prompt or prompt.startswith("#"):
                continue
            print(f"[{i}/{len(prompts)}] Processing: {prompt[:60]}...")
            resp = client.chat(prompt, model=args.model or config.model)
            out_file = out_dir / f"result_{i:03d}.md"
            out_file.write_text(f"# Prompt\n\n{prompt}\n\n# Response\n\n{resp.content}\n")
            print(f"  -> {out_file}")
    print("Done.")


def cmd_config(args: argparse.Namespace, config: DeepSeekConfig) -> None:
    if args.init:
        path = save_config(config)
        print(f"Config file created at {path}")
        return
    if args.show:
        print(f"api_base:    {config.api_base}")
        print(f"model:       {config.model}")
        print(f"temperature: {config.temperature}")
        print(f"max_tokens:  {config.max_tokens}")
        print(f"log_level:   {config.log_level}")
        print(f"api_key:     {'***' + config.api_key[-4:] if config.api_key else '(not set)'}")
        return
    if args.set_value:
        for item in args.set_value:
            key, _, value = item.partition("=")
            if hasattr(config, key):
                current = getattr(config, key)
                if isinstance(current, float):
                    value = float(value)  # type: ignore[assignment]
                elif isinstance(current, int):
                    value = int(value)  # type: ignore[assignment]
                setattr(config, key, value)
            else:
                config.extra[key] = value
        path = save_config(config)
        print(f"Configuration saved to {path}")


_COMMANDS = {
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
