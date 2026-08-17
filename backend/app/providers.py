from __future__ import annotations

import logging
import os
import re

from .env_helpers import is_placeholder_api_key
from .llm_client import LLMClient
from .agent_parliament_protocol import ProviderAdapter

_PROVIDER_KEY_PATTERN = re.compile(r"^LLM_PROVIDER_([A-Z0-9_]+)_API_KEY$")

logger = logging.getLogger(__name__)


def discover_providers() -> dict[str, tuple[str, str]]:
    """扫描 LLM_PROVIDER_<NAME>_API_KEY / _BASE_URL 环境变量对。

    只有 API_KEY 和 BASE_URL 都存在、且 API_KEY 不是占位符时，
    该 provider 才算已配置。provider 名统一转小写。
    """
    discovered: dict[str, tuple[str, str]] = {}
    for env_name, api_key in os.environ.items():
        match = _PROVIDER_KEY_PATTERN.match(env_name)
        if not match:
            continue
        raw_name = match.group(1)
        base_url = os.environ.get(f"LLM_PROVIDER_{raw_name}_BASE_URL")
        if not base_url or not base_url.strip():
            logger.debug("provider '%s' 被忽略：缺少 BASE_URL", raw_name.lower())
            continue
        if not api_key or is_placeholder_api_key(api_key):
            logger.debug("provider '%s' 被忽略：API_KEY 缺失或为占位符", raw_name.lower())
            continue
        discovered[raw_name.lower()] = (api_key, base_url.strip())
    logger.debug("discover_providers 发现 %d 个 provider: %s", len(discovered), sorted(discovered.keys()))
    return discovered


def build_provider_clients(timeout_seconds: float = 60) -> dict[str, LLMClient]:
    """为每个已发现的 provider 构建一个 LLMClient（model 留空，由角色调用时指定）。"""
    clients: dict[str, LLMClient] = {}
    for name, (api_key, base_url) in discover_providers().items():
        clients[name] = LLMClient(api_key=api_key, base_url=base_url, model="", timeout_seconds=timeout_seconds)
    return clients


def build_provider_adapters(
    default_client: LLMClient,
    provider_clients: dict[str, LLMClient] | None = None,
) -> dict[str, ProviderAdapter]:
    adapters = {"default": ProviderAdapter("default", default_client)}
    for name, client in (provider_clients or {}).items():
        adapters[name] = ProviderAdapter(name, client)
    return adapters
