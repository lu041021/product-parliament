"""Startup-level tests for backend_server.py non-loopback guard,
and request-layer protection tests for sensitive settings endpoints."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
SERVER_SCRIPT = BACKEND_ROOT / "backend_server.py"
PYTHON = sys.executable


def _run_server(host: str, env_extra: dict[str, str] | None = None, timeout: float = 4.0) -> subprocess.CompletedProcess:
    env = {**os.environ, **(env_extra or {})}
    env.pop("PP_ALLOW_REMOTE", None)
    env.pop("PP_BOUND_HOST", None)
    if env_extra:
        for k, v in env_extra.items():
            env[k] = v
    return subprocess.run(
        [PYTHON, str(SERVER_SCRIPT), "--host", host, "--port", "19753"],
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=str(BACKEND_ROOT),
    )


def test_non_loopback_without_pp_allow_remote_exits_nonzero():
    result = _run_server("0.0.0.0")
    assert result.returncode != 0
    assert "PP_ALLOW_REMOTE" in result.stderr


def test_non_loopback_error_message_names_the_host():
    result = _run_server("0.0.0.0")
    assert "0.0.0.0" in result.stderr


def test_direct_app_import_blocks_non_loopback_without_allow_remote(tmp_path: Path):
    env = {**os.environ, "PP_BOUND_HOST": "0.0.0.0"}
    env.pop("PP_ALLOW_REMOTE", None)
    env["PRODUCT_PARLIAMENT_DB_PATH"] = str(tmp_path / "direct-import.sqlite3")

    result = subprocess.run(
        [PYTHON, "-c", "import app.main"],
        env=env,
        capture_output=True,
        text=True,
        cwd=str(BACKEND_ROOT),
        timeout=5.0,
    )

    assert result.returncode != 0
    assert "STARTUP BLOCKED" in result.stderr
    assert "PP_ALLOW_REMOTE" in result.stderr


def test_loopback_does_not_trigger_startup_guard():
    # loopback should pass the guard and try to start uvicorn
    try:
        result = _run_server("127.0.0.1", timeout=3.0)
    except subprocess.TimeoutExpired:
        return  # uvicorn is running — guard did not fire
    assert "STARTUP BLOCKED" not in result.stderr
    assert result.returncode != 1 or "PP_ALLOW_REMOTE" not in result.stderr


def test_non_loopback_with_pp_allow_remote_passes_guard():
    # with PP_ALLOW_REMOTE=1 the guard should not block startup
    try:
        result = _run_server("0.0.0.0", env_extra={"PP_ALLOW_REMOTE": "1"}, timeout=3.0)
    except subprocess.TimeoutExpired:
        return  # uvicorn started — guard allowed it through
    assert "STARTUP BLOCKED" not in result.stderr


# ---------------------------------------------------------------------------
# Request-layer protection tests. The scope wrapper simulates a remote peer
# without binding a network socket.
# ---------------------------------------------------------------------------

_SETTINGS_URL = "/api/v1/product-parliament/settings/model-config"
_SETTINGS_TEST_URL = f"{_SETTINGS_URL}/test"
_REMOTE_ADMIN_TOKEN = "test-remote-admin-token"


class RemoteScope:
    def __init__(self, inner_app, client_ip: str):
        self.inner_app = inner_app
        self.client_ip = client_ip

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            scope = {**scope, "client": (self.client_ip, 9999)}
        await self.inner_app(scope, receive, send)


def _make_settings_client(client_ip: str):
    from fastapi.testclient import TestClient
    from app.main import create_app

    return TestClient(RemoteScope(create_app(), client_ip), raise_server_exceptions=False)


def _settings_requests(client, headers: dict[str, str] | None = None) -> list[int]:
    return [
        client.get(_SETTINGS_URL, headers=headers).status_code,
        client.post(_SETTINGS_URL, headers=headers, json={"model": "gpt-4o-mini"}).status_code,
        client.post(_SETTINGS_TEST_URL, headers=headers, json={"baseUrl": "not-a-url"}).status_code,
    ]


def _configure_settings_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("LLM_API_KEY", "sk-test-123456")
    monkeypatch.setenv("LLM_MODEL", "gpt-4o-mini")
    monkeypatch.setattr("app.routes.settings._resolve_env_path", lambda: tmp_path / ".env")


def test_default_remote_settings_requests_are_forbidden(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    _configure_settings_env(monkeypatch, tmp_path)
    monkeypatch.delenv("PP_ALLOW_REMOTE", raising=False)
    monkeypatch.delenv("PP_REMOTE_ADMIN_TOKEN", raising=False)

    assert _settings_requests(_make_settings_client("10.0.0.1")) == [403, 403, 403]


def test_remote_settings_require_configured_token(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    _configure_settings_env(monkeypatch, tmp_path)
    monkeypatch.setenv("PP_ALLOW_REMOTE", "1")
    monkeypatch.delenv("PP_REMOTE_ADMIN_TOKEN", raising=False)

    assert _settings_requests(_make_settings_client("10.0.0.1")) == [403, 403, 403]


def test_remote_settings_require_bearer_header(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    _configure_settings_env(monkeypatch, tmp_path)
    monkeypatch.setenv("PP_ALLOW_REMOTE", "1")
    monkeypatch.setenv("PP_REMOTE_ADMIN_TOKEN", _REMOTE_ADMIN_TOKEN)

    assert _settings_requests(_make_settings_client("10.0.0.1")) == [403, 403, 403]


def test_remote_settings_reject_wrong_bearer_token(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    _configure_settings_env(monkeypatch, tmp_path)
    monkeypatch.setenv("PP_ALLOW_REMOTE", "1")
    monkeypatch.setenv("PP_REMOTE_ADMIN_TOKEN", _REMOTE_ADMIN_TOKEN)

    assert _settings_requests(
        _make_settings_client("10.0.0.1"),
        headers={"Authorization": "Bearer wrong-test-token"},
    ) == [403, 403, 403]


def test_remote_settings_accept_correct_bearer_token(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    _configure_settings_env(monkeypatch, tmp_path)
    monkeypatch.setenv("PP_ALLOW_REMOTE", "1")
    monkeypatch.setenv("PP_REMOTE_ADMIN_TOKEN", _REMOTE_ADMIN_TOKEN)

    assert _settings_requests(
        _make_settings_client("10.0.0.1"),
        headers={"Authorization": f"Bearer {_REMOTE_ADMIN_TOKEN}"},
    ) == [200, 200, 200]


def test_loopback_settings_requests_need_no_remote_token(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    _configure_settings_env(monkeypatch, tmp_path)
    monkeypatch.setenv("PP_ALLOW_REMOTE", "1")
    monkeypatch.delenv("PP_REMOTE_ADMIN_TOKEN", raising=False)

    assert _settings_requests(_make_settings_client("127.0.0.1")) == [200, 200, 200]
