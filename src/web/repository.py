"""Repository helpers for the browser-based agent interface."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

_GITHUB_HTTPS_RE = re.compile(r"^https://github\.com/(?P<owner>[^/]+)/(?P<repo>[^/]+?)(?:\.git)?/?$")
_GITHUB_SSH_RE = re.compile(r"^git@github\.com:(?P<owner>[^/]+)/(?P<repo>[^/]+?)(?:\.git)?$")
_DEFAULT_REPOS_ROOT = Path.home() / ".deepseek" / "repositories"


@dataclass
class RepositoryConnection:
    """Resolved repository metadata returned to the web interface."""

    source: str
    source_type: str
    workspace_root: str
    repo_name: str
    repo_owner: str | None = None
    branch: str = ""
    status: str = ""
    cloned: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "source": self.source,
            "source_type": self.source_type,
            "workspace_root": self.workspace_root,
            "repo_name": self.repo_name,
            "repo_owner": self.repo_owner,
            "branch": self.branch,
            "status": self.status,
            "cloned": self.cloned,
        }


class RepositoryManager:
    """Open local repositories or clone GitHub repositories into a managed root."""

    def __init__(self, repos_root: Path | None = None) -> None:
        self.repos_root = (repos_root or _DEFAULT_REPOS_ROOT).expanduser().resolve()

    def connect(self, source: str, branch: str | None = None) -> RepositoryConnection:
        normalized = source.strip()
        if not normalized:
            raise ValueError("Repository source is required.")

        github_match = _parse_github_source(normalized)
        if github_match is not None:
            owner, repo = github_match
            return self._connect_github(normalized, owner=owner, repo=repo, branch=branch)
        return self._connect_local(normalized)

    def _connect_local(self, source: str) -> RepositoryConnection:
        path = Path(source).expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"Repository path does not exist: {source}")
        if not (path / ".git").exists():
            raise ValueError("The selected path is not a git repository.")

        branch = self._git_output(path, ["branch", "--show-current"], allow_failure=True)
        status = self._git_output(path, ["status", "--short", "--branch"], allow_failure=True)
        return RepositoryConnection(
            source=source,
            source_type="local",
            workspace_root=str(path),
            repo_name=path.name,
            branch=branch,
            status=status,
        )

    def _connect_github(self, source: str, *, owner: str, repo: str, branch: str | None) -> RepositoryConnection:
        target = self.repos_root / owner / repo
        cloned = False
        if target.exists() and not (target / ".git").exists():
            raise ValueError(f"Target path already exists and is not a git repository: {target}")

        if not (target / ".git").exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            command = ["git", "clone", "--depth", "1"]
            if branch:
                command.extend(["--branch", branch])
            command.extend([source, str(target)])
            self._run(command, cwd=self.repos_root)
            cloned = True

        current_branch = self._git_output(target, ["branch", "--show-current"], allow_failure=True)
        status = self._git_output(target, ["status", "--short", "--branch"], allow_failure=True)
        return RepositoryConnection(
            source=source,
            source_type="github",
            workspace_root=str(target),
            repo_name=repo,
            repo_owner=owner,
            branch=current_branch or (branch or ""),
            status=status,
            cloned=cloned,
        )

    def _git_output(self, repo_root: Path, args: list[str], *, allow_failure: bool = False) -> str:
        command = ["git", "-c", f"safe.directory={repo_root}", *args]
        result = self._run(command, cwd=repo_root, allow_failure=allow_failure)
        return (result.stdout or result.stderr).strip()

    @staticmethod
    def _run(command: list[str], *, cwd: Path, allow_failure: bool = False) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            command,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0 and not allow_failure:
            stderr = (result.stderr or result.stdout).strip()
            raise RuntimeError(stderr or f"Command failed: {' '.join(command)}")
        return result


def _parse_github_source(source: str) -> tuple[str, str] | None:
    for pattern in (_GITHUB_HTTPS_RE, _GITHUB_SSH_RE):
        match = pattern.match(source)
        if match is not None:
            return match.group("owner"), match.group("repo")
    return None