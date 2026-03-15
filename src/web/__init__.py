"""Browser-based React interface helpers."""

from src.web.repository import RepositoryConnection, RepositoryManager
from src.web.server import serve_react_app
from src.web.service import WebAgentService, serialize_result

__all__ = [
    "RepositoryConnection",
    "RepositoryManager",
    "WebAgentService",
    "serialize_result",
    "serve_react_app",
]