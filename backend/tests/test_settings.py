from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.llm_client import LLMCompletionResult
from app.main import create_app
from app.env_helpers import mask_api_key, is_placeholder_api_key, update_env_file


# ---------------------------------------------------------------------------
# env_helpers unit tests
# ---------------------------------------------------------------------------

def test_mask_api_key_short():
    assert mask_api_key("sk-ab") == "sk-...****"


def test_mask_api_key_normal():
    result = mask_api_key("sk-test-value-123456")
    assert result.startswith("sk-")
    assert "3456" in result
    assert "test-value" not in result


def test_is_placeholder_returns_true_for_placeholder():
    assert is_placeholder_api_key("your-api-key-here") is True
    assert is_placeholder_api_key("") is True
    assert is_placeholder_api_key(None) is True


def test_is_placeholder_returns_false_for_real_key():
    assert is_placeholder_api_key("sk-test-value-123456") is False


def test_update_env_file_replaces_existing_key(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_API_KEY=old-value\nLLM_MODEL=gpt-4o-mini\n", encoding="utf-8")
    update_env_file(env_file, {"LLM_API_KEY": "sk-test-value-123456"})
    content = env_file.read_text(encoding="utf-8")
    assert "sk-test-value-123456" in content
    assert "old-value" not in content
    assert "LLM_MODEL=gpt-4o-mini" in content


def test_update_env_file_appends_new_key(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_MODEL=gpt-4o-mini\n", encoding="utf-8")
    update_env_file(env_file, {"LLM_API_KEY": "sk-test-value-123456"})
    content = env_file.read_text(encoding="utf-8")
    assert "LLM_API_KEY=sk-test-value-123456" in content
    assert "LLM_MODEL=gpt-4o-mini" in content


def test_update_env_file_preserves_comments(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("# My config\nLLM_API_KEY=old\n# end\n", encoding="utf-8")
    update_env_file(env_file, {"LLM_API_KEY": "sk-test-value-123456"})
    content = env_file.read_text(encoding="utf-8")
    assert "# My config" in content
    assert "# end" in content


# ---------------------------------------------------------------------------
# Helpers to build test client with injected env
# ---------------------------------------------------------------------------

def make_client(env_overrides: dict[str, str] | None = None) -> TestClient:
    overrides = {
        "LLM_API_KEY": "",
        "LLM_MODEL": "gpt-4o-mini",
        "LLM_BASE_URL": "https://api.openai.com/v1",
        **(env_overrides or {}),
    }
    with patch.dict(os.environ, overrides, clear=False):
        app = create_app()
    return TestClient(app)


def _completion_result(content: str = "ok") -> LLMCompletionResult:
    return LLMCompletionResult(
        content=content,
        usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    )


# ---------------------------------------------------------------------------
# GET /settings/model-config
# ---------------------------------------------------------------------------

def test_get_config_no_key_returns_not_configured():
    client = make_client({"LLM_API_KEY": ""})
    with patch.dict(os.environ, {"LLM_API_KEY": ""}):
        resp = client.get("/api/v1/product-parliament/settings/model-config")
    assert resp.status_code == 200
    data = resp.json()
    assert data["apiKeyConfigured"] is False
    assert data["envReady"] is False
    assert data["apiKeyPreview"] == ""


def test_get_config_with_real_key_returns_mask_not_full_key():
    client = make_client({"LLM_API_KEY": "sk-test-value-123456", "LLM_MODEL": "gpt-4o-mini"})
    with patch.dict(os.environ, {"LLM_API_KEY": "sk-test-value-123456", "LLM_MODEL": "gpt-4o-mini"}):
        resp = client.get("/api/v1/product-parliament/settings/model-config")
    assert resp.status_code == 200
    data = resp.json()
    assert data["apiKeyConfigured"] is True
    assert "sk-test-value-123456" not in data["apiKeyPreview"]
    assert "3456" in data["apiKeyPreview"]
    assert data["model"] == "gpt-4o-mini"


def test_get_config_placeholder_key_is_not_configured():
    client = make_client({"LLM_API_KEY": "your-api-key-here"})
    with patch.dict(os.environ, {"LLM_API_KEY": "your-api-key-here"}):
        resp = client.get("/api/v1/product-parliament/settings/model-config")
    assert resp.status_code == 200
    data = resp.json()
    assert data["apiKeyConfigured"] is False


def test_get_config_reports_available_providers():
    """availableProviders 应反映 LLM_PROVIDER_<NAME>_API_KEY/_BASE_URL 里已配置的 provider。"""
    overrides = {
        "LLM_PROVIDER_DEEPSEEK_API_KEY": "sk-real-key-123",
        "LLM_PROVIDER_DEEPSEEK_BASE_URL": "https://api.deepseek.com/v1",
    }
    client = make_client(overrides)
    with patch.dict(os.environ, overrides):
        resp = client.get("/api/v1/product-parliament/settings/model-config")
    assert resp.status_code == 200
    data = resp.json()
    assert "deepseek" in data["availableProviders"]


def test_get_config_no_providers_returns_empty_list():
    client = make_client()
    resp = client.get("/api/v1/product-parliament/settings/model-config")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data["availableProviders"], list)


def test_get_config_includes_gpt_5_4_mini():
    client = make_client()
    resp = client.get("/api/v1/product-parliament/settings/model-config")
    assert resp.status_code == 200
    assert "gpt-5.4-mini" in resp.json()["availableModels"]


# ---------------------------------------------------------------------------
# POST /settings/model-config  (save)
# ---------------------------------------------------------------------------

def test_save_empty_api_key_does_not_overwrite(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_API_KEY=sk-test-value-123456\n", encoding="utf-8")

    with patch("app.routes.settings._resolve_env_path", return_value=env_file):
        with patch.dict(os.environ, {"LLM_API_KEY": "sk-test-value-123456"}):
            app = create_app()
            client = TestClient(app)
            resp = client.post(
                "/api/v1/product-parliament/settings/model-config",
                json={"apiKey": "", "model": "gpt-4.1-mini", "baseUrl": ""},
            )

    assert resp.status_code == 200
    content = env_file.read_text(encoding="utf-8")
    assert "sk-test-value-123456" in content


def test_save_new_key_response_does_not_contain_full_key(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_MODEL=gpt-4o-mini\n", encoding="utf-8")

    with patch("app.routes.settings._resolve_env_path", return_value=env_file):
        with patch.dict(os.environ, {"LLM_API_KEY": ""}):
            app = create_app()
            client = TestClient(app)
            resp = client.post(
                "/api/v1/product-parliament/settings/model-config",
                json={"apiKey": "sk-test-value-654321", "model": "", "baseUrl": ""},
            )

    assert resp.status_code == 200
    data = resp.json()
    assert "sk-test-value-654321" not in resp.text
    assert data["ok"] is True
    assert data["requiresRestart"] is True


def test_save_invalid_base_url_returns_422():
    client = make_client()
    with patch.dict(os.environ, {"LLM_API_KEY": ""}):
        resp = client.post(
            "/api/v1/product-parliament/settings/model-config",
            json={"apiKey": "", "model": "", "baseUrl": "not-a-url"},
        )
    assert resp.status_code == 422


def test_save_updates_model_and_preserves_other_fields(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "LLM_API_KEY=sk-test-value-123456\nLLM_MODEL=gpt-4o-mini\nFRONTEND_ORIGINS=http://localhost:5173\n",
        encoding="utf-8",
    )

    with patch("app.routes.settings._resolve_env_path", return_value=env_file):
        with patch.dict(os.environ, {"LLM_API_KEY": "sk-test-value-123456"}):
            app = create_app()
            client = TestClient(app)
            client.post(
                "/api/v1/product-parliament/settings/model-config",
                json={"apiKey": "", "model": "gpt-4.1-mini", "baseUrl": ""},
            )

    content = env_file.read_text(encoding="utf-8")
    assert "LLM_MODEL=gpt-4.1-mini" in content
    assert "FRONTEND_ORIGINS=http://localhost:5173" in content
    assert "sk-test-value-123456" in content


# ---------------------------------------------------------------------------
# POST /settings/model-config/test
# ---------------------------------------------------------------------------

def test_test_config_no_key_returns_ok_false():
    client = make_client({"LLM_API_KEY": ""})
    with patch.dict(os.environ, {"LLM_API_KEY": ""}):
        resp = client.post(
            "/api/v1/product-parliament/settings/model-config/test",
            json={},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is False
    assert "Key" in data["message"] or "key" in data["message"]


def test_test_config_success_with_mock_llm():
    class CompletionProbe:
        def __init__(self, content: str) -> None:
            self._content = content
            self.content_accessed = False
            self.usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

        @property
        def content(self) -> str:
            self.content_accessed = True
            return self._content

    probe = CompletionProbe("ok")
    mock_client = MagicMock()
    mock_client.complete_text.return_value = probe

    with patch("app.routes.settings.LLMClient", return_value=mock_client):
        with patch.dict(os.environ, {"LLM_API_KEY": "sk-test-value-123456"}):
            app = create_app()
            client = TestClient(app)
            resp = client.post(
                "/api/v1/product-parliament/settings/model-config/test",
                json={"apiKey": "sk-test-value-123456"},
            )

    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert probe.content_accessed is True
    assert "sk-test-value-123456" not in resp.text


def test_test_config_custom_base_url_without_api_key_is_rejected():
    """自定义 baseUrl 但不传 apiKey 时必须拒绝，禁止隐式复用生产密钥 (SSRF 止血)。"""
    with patch("app.routes.settings.LLMClient") as mock_llm_client:
        with patch.dict(os.environ, {"LLM_API_KEY": "sk-prod-secret-999999"}):
            app = create_app()
            client = TestClient(app)
            resp = client.post(
                "/api/v1/product-parliament/settings/model-config/test",
                json={"baseUrl": "https://attacker.example.com/v1"},
            )

    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is False
    assert "API Key" in data["message"] or "api key" in data["message"].lower()
    mock_llm_client.assert_not_called()
    assert "sk-prod-secret-999999" not in resp.text


def test_test_config_custom_base_url_with_explicit_api_key_proceeds():
    """自定义 baseUrl + 显式 apiKey 时走正常测试流程。"""
    mock_client = MagicMock()
    mock_client.complete_text.return_value = _completion_result()

    with patch("app.routes.settings.LLMClient", return_value=mock_client) as mock_llm_client:
        with patch.dict(os.environ, {"LLM_API_KEY": "sk-prod-secret-999999"}):
            app = create_app()
            client = TestClient(app)
            resp = client.post(
                "/api/v1/product-parliament/settings/model-config/test",
                json={"baseUrl": "https://custom.example.com/v1", "apiKey": "sk-user-supplied-111111"},
            )

    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    _, kwargs = mock_llm_client.call_args
    assert kwargs["api_key"] == "sk-user-supplied-111111"
    assert kwargs["base_url"] == "https://custom.example.com/v1"


def test_test_config_custom_base_url_rejects_invalid_protocol():
    with patch.dict(os.environ, {"LLM_API_KEY": "sk-prod-secret-999999"}):
        app = create_app()
        client = TestClient(app)
        resp = client.post(
            "/api/v1/product-parliament/settings/model-config/test",
            json={"baseUrl": "file:///etc/passwd", "apiKey": "sk-user-supplied-111111"},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is False
    assert "http" in data["message"]


def test_test_config_no_base_url_still_uses_saved_key():
    """不传 baseUrl 时保持原有行为：使用已保存的生产配置。"""
    mock_client = MagicMock()
    mock_client.complete_text.return_value = _completion_result()

    with patch("app.routes.settings.LLMClient", return_value=mock_client):
        with patch.dict(os.environ, {"LLM_API_KEY": "sk-prod-secret-999999"}):
            app = create_app()
            client = TestClient(app)
            resp = client.post(
                "/api/v1/product-parliament/settings/model-config/test",
                json={},
            )

    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True


def test_test_config_llm_error_returns_safe_message():
    from app.llm_client import LLMUpstreamError

    mock_client = MagicMock()
    mock_client.complete_text.side_effect = LLMUpstreamError("Upstream HTTP error: 401")

    with patch("app.routes.settings.LLMClient", return_value=mock_client):
        with patch.dict(os.environ, {"LLM_API_KEY": "sk-test-value-123456"}):
            app = create_app()
            client = TestClient(app)
            resp = client.post(
                "/api/v1/product-parliament/settings/model-config/test",
                json={"apiKey": "sk-test-value-123456"},
            )

    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is False
    assert "sk-test-value-123456" not in resp.text
    assert "认证" in data["message"] or "失败" in data["message"]


@pytest.mark.parametrize("target_url", [
    "http://127.0.0.1/v1",
    "http://localhost/v1",
    "http://192.168.1.1/v1",
    "http://10.0.0.1/v1",
    "http://172.16.0.1/v1",
    "http://169.254.169.254/latest/meta-data/",  # AWS metadata
    "http://[::1]/v1",
])
def test_test_config_ssrf_private_address_is_rejected(target_url: str):
    """custom baseUrl 指向内网/回环/元数据地址必须被拒绝。"""
    with patch("app.routes.settings.LLMClient") as mock_llm:
        with patch.dict(os.environ, {"LLM_API_KEY": "sk-prod-secret-999999"}):
            app = create_app()
            client = TestClient(app)
            resp = client.post(
                "/api/v1/product-parliament/settings/model-config/test",
                json={"baseUrl": target_url, "apiKey": "sk-user-supplied-111111"},
            )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is False, f"Expected rejection for {target_url}"
    assert "内网" in data["message"] or "回环" in data["message"] or "保留" in data["message"]
    mock_llm.assert_not_called()
