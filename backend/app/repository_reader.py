from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path


MAX_REPOSITORY_OUTPUT_BYTES = 200_000
REPOSITORY_COMMAND_TIMEOUT_SECONDS = 5


class RepositoryReadError(ValueError):
    pass


@dataclass(frozen=True)
class RepositorySnapshot:
    repository_path: str
    branch: str
    status: str
    diff: str
    fetched_at: str
    source: str = "local_git_readonly"

    def to_dict(self) -> dict[str, str]:
        return {
            "repository_path": self.repository_path,
            "branch": self.branch,
            "status": self.status,
            "diff": self.diff,
            "fetched_at": self.fetched_at,
            "source": self.source,
        }


class RepositoryReader:
    def __init__(self, repository_path: str) -> None:
        self.root = self._validate_repository_path(repository_path)

    @staticmethod
    def _validate_repository_path(repository_path: str) -> Path:
        raw = repository_path.strip()
        if not raw:
            raise RepositoryReadError("project repository path is not configured")
        root = Path(raw).expanduser().resolve()
        if not root.is_dir():
            raise RepositoryReadError("project repository path is not a directory")
        if not (root / ".git").exists():
            raise RepositoryReadError("project repository path is not a git repository root")
        return root

    @staticmethod
    def _redact_sensitive(value: str) -> str:
        patterns = (
            r"(?i)\bsk-[A-Za-z0-9_-]{12,}",
            r"(?i)(?:api[_-]?key|access[_-]?token|secret|password)\s*[:=]\s*[^\s]+",
            r"(?i)authorization\s*:\s*bearer\s+[^\s]+",
        )
        redacted = value
        for pattern in patterns:
            redacted = re.sub(pattern, "[REDACTED]", redacted)
        return redacted

    def _run(self, args: tuple[str, ...]) -> str:
        try:
            completed = subprocess.run(
                ["git", *args],
                cwd=self.root,
                shell=False,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=REPOSITORY_COMMAND_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RepositoryReadError("git read operation timed out") from exc
        except OSError as exc:
            raise RepositoryReadError("git is not available on this machine") from exc

        output = bytes(completed.stdout or b"")
        error = bytes(completed.stderr or b"")
        if len(output) > MAX_REPOSITORY_OUTPUT_BYTES:
            raise RepositoryReadError("git output exceeds the read limit")
        if completed.returncode != 0:
            message = self._redact_sensitive(error.decode("utf-8", errors="replace")).strip()
            raise RepositoryReadError(message or "git read operation failed")
        return self._redact_sensitive(output.decode("utf-8", errors="replace"))

    def branch(self) -> str:
        return self._run(("rev-parse", "--abbrev-ref", "HEAD")).strip()

    def status(self) -> str:
        return self._run(("status", "--short", "--untracked-files=normal"))

    def diff(self) -> str:
        return self._run(("diff", "--no-ext-diff", "--no-color", "--"))

    def file_content(self, relative_path: str) -> str:
        candidate = Path(relative_path.strip())
        if not relative_path.strip() or candidate.is_absolute() or ".." in candidate.parts:
            raise RepositoryReadError("file path must stay inside the configured repository")
        resolved = (self.root / candidate).resolve()
        if resolved != self.root and self.root not in resolved.parents:
            raise RepositoryReadError("file path must stay inside the configured repository")
        if not resolved.is_file():
            raise RepositoryReadError("requested file does not exist")
        git_path = candidate.as_posix()
        return self._run(("show", "--no-ext-diff", "--format=", f"HEAD:{git_path}"))

    def snapshot(self, fetched_at: str, file_path: str | None = None) -> dict[str, str]:
        snapshot = RepositorySnapshot(
            repository_path=str(self.root),
            branch=self.branch(),
            status=self.status(),
            diff=self.diff(),
            fetched_at=fetched_at,
        ).to_dict()
        if file_path:
            snapshot["file_path"] = file_path
            snapshot["file_content"] = self.file_content(file_path)
        return snapshot
