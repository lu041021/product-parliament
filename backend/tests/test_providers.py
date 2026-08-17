"""
providers.py 单测 —— 验证 LLM_PROVIDER_<NAME>_API_KEY / _BASE_URL 环境变量扫描逻辑。
"""
from __future__ import annotations

import pytest

from app.providers import build_provider_clients, discover_providers


def _set_env(monkeypatch: pytest.MonkeyPatch, env: dict[str, str]) -> None:
    """用一份干净的 environ 替换当前进程环境，避免真实 .env 里的 provider 变量污染断言。"""
    monkeypatch.setattr("app.providers.os.environ", env)


def test_discover_providers_pairs_matching_key_and_base_url(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_env(monkeypatch, {
        "LLM_PROVIDER_OPENAI_API_KEY": "sk-real-key-123",
        "LLM_PROVIDER_OPENAI_BASE_URL": "https://api.openai.com/v1",
    })
    result = discover_providers()
    assert result == {"openai": ("sk-real-key-123", "https://api.openai.com/v1")}


def test_discover_providers_lowercases_name(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_env(monkeypatch, {
        "LLM_PROVIDER_DEEPSEEK_API_KEY": "sk-real-key-456",
        "LLM_PROVIDER_DEEPSEEK_BASE_URL": "https://api.deepseek.com/v1",
    })
    result = discover_providers()
    assert "deepseek" in result
    assert "DEEPSEEK" not in result


def test_discover_providers_filters_missing_base_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """只有 API_KEY 没有 BASE_URL 的 provider 应被忽略。"""
    _set_env(monkeypatch, {
        "LLM_PROVIDER_OPENAI_API_KEY": "sk-real-key-123",
    })
    result = discover_providers()
    assert result == {}


def test_discover_providers_filters_missing_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """只有 BASE_URL 没有 API_KEY 的 provider 应被忽略。"""
    _set_env(monkeypatch, {
        "LLM_PROVIDER_OPENAI_BASE_URL": "https://api.openai.com/v1",
    })
    result = discover_providers()
    assert result == {}


def test_discover_providers_filters_placeholder_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """API_KEY 是占位符（如 your-api-key）时应被过滤，不算已配置。"""
    _set_env(monkeypatch, {
        "LLM_PROVIDER_OPENAI_API_KEY": "your-api-key-here",
        "LLM_PROVIDER_OPENAI_BASE_URL": "https://api.openai.com/v1",
    })
    result = discover_providers()
    assert result == {}


def test_discover_providers_filters_blank_base_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """BASE_URL 存在但是空字符串/纯空格时应被忽略。"""
    _set_env(monkeypatch, {
        "LLM_PROVIDER_OPENAI_API_KEY": "sk-real-key-123",
        "LLM_PROVIDER_OPENAI_BASE_URL": "   ",
    })
    result = discover_providers()
    assert result == {}


def test_discover_providers_multiple_providers(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_env(monkeypatch, {
        "LLM_PROVIDER_OPENAI_API_KEY": "sk-real-key-123",
        "LLM_PROVIDER_OPENAI_BASE_URL": "https://api.openai.com/v1",
        "LLM_PROVIDER_DEEPSEEK_API_KEY": "sk-real-key-456",
        "LLM_PROVIDER_DEEPSEEK_BASE_URL": "https://api.deepseek.com/v1",
    })
    result = discover_providers()
    assert set(result.keys()) == {"openai", "deepseek"}


def test_discover_providers_ignores_unrelated_env_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_env(monkeypatch, {
        "LLM_API_KEY": "sk-default-key",
        "LLM_BASE_URL": "https://default.example.com/v1",
        "PATH": "/usr/bin",
    })
    result = discover_providers()
    assert result == {}


def test_build_provider_clients_builds_one_client_per_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_env(monkeypatch, {
        "LLM_PROVIDER_OPENAI_API_KEY": "sk-real-key-123",
        "LLM_PROVIDER_OPENAI_BASE_URL": "https://api.openai.com/v1",
        "LLM_PROVIDER_DEEPSEEK_API_KEY": "sk-real-key-456",
        "LLM_PROVIDER_DEEPSEEK_BASE_URL": "https://api.deepseek.com/v1",
    })
    clients = build_provider_clients(timeout_seconds=30)
    assert set(clients.keys()) == {"openai", "deepseek"}
    assert clients["openai"].base_url == "https://api.openai.com/v1"
    assert clients["deepseek"].base_url == "https://api.deepseek.com/v1"


def test_build_provider_clients_empty_when_none_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_env(monkeypatch, {})
    assert build_provider_clients() == {}
