"""HTTP server that exposes the React UI and shared agent APIs."""

from __future__ import annotations

import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from src.web.repository import RepositoryManager
from src.web.service import WebAgentService

_STATIC_DIR = Path(__file__).with_name("static")


def serve_react_app(
    host: str = "127.0.0.1",
    port: int = 8000,
    *,
    repos_root: str | None = None,
    static_dir: str | None = None,
) -> None:
    """Start the browser UI server."""
    repository_manager = RepositoryManager(Path(repos_root).expanduser() if repos_root else None)
    service = WebAgentService(repository_manager=repository_manager)
    handler = _build_handler(service=service, static_root=Path(static_dir).expanduser() if static_dir else _STATIC_DIR)
    server = ThreadingHTTPServer((host, port), handler)
    try:
        print(f"DeepSeek React UI available at http://{host}:{port}")
        server.serve_forever()
    finally:
        server.server_close()


def _build_handler(*, service: WebAgentService, static_root: Path) -> type[BaseHTTPRequestHandler]:
    class DeepSeekReactHandler(BaseHTTPRequestHandler):
        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(HTTPStatus.NO_CONTENT)
            self._send_cors_headers()
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path == "/api/health":
                self._write_json(HTTPStatus.OK, service.health())
                return
            if parsed.path.startswith("/api/"):
                self._write_json(HTTPStatus.NOT_FOUND, {"error": "Unknown API route."})
                return
            self._serve_static(parsed.path)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            try:
                payload = self._read_json_body()
                if parsed.path == "/api/repositories/connect":
                    response = service.connect_repository(payload)
                elif parsed.path == "/api/agent/start":
                    response = service.start_turn(payload)
                elif parsed.path == "/api/agent/resume":
                    response = service.resume_turn(payload)
                else:
                    self._write_json(HTTPStatus.NOT_FOUND, {"error": "Unknown API route."})
                    return
            except ValueError as exc:
                self._write_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            except FileNotFoundError as exc:
                self._write_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                return
            except RuntimeError as exc:
                self._write_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
                return
            except Exception as exc:  # pragma: no cover - defensive API guardrail
                self._write_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})
                return
            self._write_json(HTTPStatus.OK, response)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
            return None

        def _read_json_body(self) -> dict[str, Any]:
            raw_length = self.headers.get("Content-Length", "0")
            length = int(raw_length or "0")
            body = self.rfile.read(length) if length > 0 else b"{}"
            try:
                parsed = json.loads(body.decode("utf-8") or "{}")
            except json.JSONDecodeError as exc:
                raise ValueError("Request body must be valid JSON.") from exc
            if not isinstance(parsed, dict):
                raise ValueError("Request body must be a JSON object.")
            return parsed

        def _write_json(self, status: HTTPStatus, payload: dict[str, object]) -> None:
            encoded = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self._send_cors_headers()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def _serve_static(self, raw_path: str) -> None:
            requested = raw_path.lstrip("/") or "index.html"
            candidate = (static_root / requested).resolve()
            if not str(candidate).startswith(str(static_root.resolve())) or not candidate.exists() or candidate.is_dir():
                candidate = static_root / "index.html"
            content = candidate.read_bytes()
            content_type = mimetypes.guess_type(candidate.name)[0] or "text/plain"
            self.send_response(HTTPStatus.OK)
            self._send_cors_headers()
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def _send_cors_headers(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    return DeepSeekReactHandler