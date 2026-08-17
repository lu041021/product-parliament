from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.history_store import HistoryStore
from app.main import create_app
from app.repository_reader import (
    MAX_REPOSITORY_OUTPUT_BYTES,
    REPOSITORY_COMMAND_TIMEOUT_SECONDS,
    RepositoryReadError,
    RepositoryReader,
)
from test_routes import FakeService


def make_git_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
    (repo / "README.md").write_text("hello\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "README.md"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "initial"], check=True)
    return repo


def test_repository_reader_exposes_only_read_operations(tmp_path: Path) -> None:
    repo = make_git_repo(tmp_path)
    (repo / "README.md").write_text("hello\nchanged\n", encoding="utf-8")

    reader = RepositoryReader(str(repo))
    assert reader.branch()
    assert "README.md" in reader.status()
    assert "changed" in reader.diff()
    assert reader.file_content("README.md") == "hello\n"

    with pytest.raises(RepositoryReadError):
        reader.file_content("../outside.txt")
    with pytest.raises(RepositoryReadError):
        reader.file_content("missing.txt")


def test_repository_reader_rejects_unconfigured_or_non_repository_path(tmp_path: Path) -> None:
    with pytest.raises(RepositoryReadError):
        RepositoryReader("")
    with pytest.raises(RepositoryReadError):
        RepositoryReader(str(tmp_path))


def test_repository_reader_redacts_sensitive_values(tmp_path: Path) -> None:
    repo = make_git_repo(tmp_path)
    (repo / "README.md").write_text("api_key=sk-test-secret-value\n", encoding="utf-8")
    output = RepositoryReader(str(repo)).diff()
    assert "sk-test-secret-value" not in output
    assert "[REDACTED]" in output


def test_repository_reader_enforces_timeout(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    repo = make_git_repo(tmp_path)
    reader = RepositoryReader(str(repo))

    def raise_timeout(*_args, **kwargs):
        assert kwargs["timeout"] == REPOSITORY_COMMAND_TIMEOUT_SECONDS
        raise subprocess.TimeoutExpired(cmd="git", timeout=REPOSITORY_COMMAND_TIMEOUT_SECONDS)

    monkeypatch.setattr("app.repository_reader.subprocess.run", raise_timeout)
    with pytest.raises(RepositoryReadError, match="timed out"):
        reader.branch()


def test_repository_reader_enforces_output_limit(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    repo = make_git_repo(tmp_path)
    reader = RepositoryReader(str(repo))

    class Completed:
        stdout = b"x" * (MAX_REPOSITORY_OUTPUT_BYTES + 1)
        stderr = b""
        returncode = 0

    monkeypatch.setattr("app.repository_reader.subprocess.run", lambda *_args, **_kwargs: Completed())
    with pytest.raises(RepositoryReadError, match="exceeds the read limit"):
        reader.branch()


def test_project_repository_endpoint_returns_snapshot_and_source_timestamp(tmp_path: Path) -> None:
    repo = make_git_repo(tmp_path)
    client = TestClient(
        create_app(
            parliament_service=FakeService(),
            history_store=HistoryStore(tmp_path / "projects.sqlite3"),
        )
    )
    project = client.post(
        "/api/v1/product-parliament/projects",
        json={"name": "repo project", "repository_path": str(repo)},
    ).json()

    response = client.get(f"/api/v1/product-parliament/projects/{project['id']}/repository")
    assert response.status_code == 200
    assert response.json()["source"] == "local_git_readonly"
    assert response.json()["fetched_at"]

    bad_path = client.patch(
        f"/api/v1/product-parliament/projects/{project['id']}",
        json={"repository_path": str(tmp_path)},
    )
    assert bad_path.status_code == 200
    assert client.get(f"/api/v1/product-parliament/projects/{project['id']}/repository").status_code == 400
