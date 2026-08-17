from __future__ import annotations

import hmac
import ipaddress
import os
import socket
import urllib.parse
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ..env_helpers import is_placeholder_api_key, mask_api_key, update_env_file
from ..llm_client import ChatMessage, LLMClient, LLMClientError, LLMEnvironmentBlockedError
from ..providers import discover_providers

router = APIRouter(prefix="/api/v1/product-parliament/settings", tags=["settings"])

_LOOPBACK_CLIENTS = {"127.0.0.1", "::1", "localhost", "testclient"}


def _is_loopback_client(client_host: str) -> bool:
    if client_host in _LOOPBACK_CLIENTS:
        return True
    try:
        address = ipaddress.ip_address(client_host)
    except ValueError:
        return False
    return address.is_loopback


def _deny_remote_settings_access() -> None:
    raise HTTPException(status_code=403, detail="远程设置接口访问被拒绝。")


def _require_local_client(request: Request) -> None:
    # Real protection: check the connecting client's IP on every request to sensitive endpoints.
    # This works regardless of how uvicorn was started (backend_server.py or direct invocation).
    client_host = (request.client.host if request.client else "") or ""
    if _is_loopback_client(client_host):
        return
    if os.environ.get("PP_ALLOW_REMOTE") != "1":
        raise HTTPException(
            status_code=403,
            detail="settings 接口仅允许本机访问。如需远程访问，请设置 PP_ALLOW_REMOTE=1。",
        )

    configured_token = os.environ.get("PP_REMOTE_ADMIN_TOKEN", "")
    authorization = request.headers.get("Authorization", "")
    scheme, separator, presented_token = authorization.partition(" ")
    if (
        not configured_token
        or scheme != "Bearer"
        or not separator
        or not presented_token
        or " " in presented_token
        or not hmac.compare_digest(presented_token.encode("utf-8"), configured_token.encode("utf-8"))
    ):
        _deny_remote_settings_access()

AVAILABLE_MODELS = [
    "deepseek-v4-flash",
    "deepseek-v4-pro",
    "deepseek-chat",
    "deepseek-reasoner",
    "gpt-4o-mini",
    "gpt-4.1-mini",
    "gpt-4.1",
    "gpt-5.4-mini",
]


def _resolve_env_path() -> Path:
    desktop_env = Path(os.environ.get("APPDATA", "")) / "product-parliament" / ".env"
    if desktop_env.exists():
        return desktop_env
    return Path(__file__).resolve().parents[3] / ".env"


def _current_api_key() -> str | None:
    return os.getenv("LLM_API_KEY")


def _current_model() -> str:
    return os.getenv("LLM_MODEL", "gpt-4o-mini")


def _current_base_url() -> str:
    return os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")


class ModelConfigResponse(BaseModel):
    envReady: bool
    apiKeyConfigured: bool
    apiKeyPreview: str
    model: str
    baseUrl: str
    availableModels: list[str]
    availableProviders: list[str]
    requiresRestart: bool


class SaveModelConfigRequest(BaseModel):
    apiKey: str = ""
    model: str = ""
    baseUrl: str = ""


class SaveModelConfigResponse(BaseModel):
    ok: bool
    message: str
    apiKeyPreview: str
    requiresRestart: bool


class TestModelConfigRequest(BaseModel):
    apiKey: str = ""
    model: str = ""
    baseUrl: str = ""


class TestModelConfigResponse(BaseModel):
    ok: bool
    message: str
    model: str
    apiKeyPreview: str


@router.get("/model-config", response_model=ModelConfigResponse)
def get_model_config(request: Request) -> ModelConfigResponse:
    _require_local_client(request)
    key = _current_api_key()
    configured = bool(key) and not is_placeholder_api_key(key)
    return ModelConfigResponse(
        envReady=configured,
        apiKeyConfigured=configured,
        apiKeyPreview=mask_api_key(key) if configured else "",
        model=_current_model(),
        baseUrl=_current_base_url(),
        availableModels=AVAILABLE_MODELS,
        availableProviders=sorted(discover_providers().keys()),
        requiresRestart=True,
    )


@router.post("/model-config", response_model=SaveModelConfigResponse)
def save_model_config(request: Request, body: SaveModelConfigRequest) -> SaveModelConfigResponse:
    _require_local_client(request)
    updates: dict[str, str] = {}

    if body.apiKey.strip():
        updates["LLM_API_KEY"] = body.apiKey.strip()
    if body.model.strip():
        if len(body.model.strip()) > 128:
            raise HTTPException(status_code=422, detail="model 名称过长")
        updates["LLM_MODEL"] = body.model.strip()
    if body.baseUrl.strip():
        url = body.baseUrl.strip()
        if not (url.startswith("http://") or url.startswith("https://")):
            raise HTTPException(status_code=422, detail="baseUrl 必须以 http:// 或 https:// 开头")
        updates["LLM_BASE_URL"] = url

    if not updates:
        key = _current_api_key()
        configured = bool(key) and not is_placeholder_api_key(key)
        return SaveModelConfigResponse(
            ok=True,
            message="无需更新",
            apiKeyPreview=mask_api_key(key) if configured else "",
            requiresRestart=True,
        )

    env_path = _resolve_env_path()
    update_env_file(env_path, updates)

    effective_key = updates.get("LLM_API_KEY") or _current_api_key()
    configured = bool(effective_key) and not is_placeholder_api_key(effective_key)
    return SaveModelConfigResponse(
        ok=True,
        message="保存成功，重启应用后生效。",
        apiKeyPreview=mask_api_key(effective_key) if configured else "",
        requiresRestart=True,
    )


@router.post("/model-config/test", response_model=TestModelConfigResponse)
def test_model_config(request: Request, body: TestModelConfigRequest) -> TestModelConfigResponse:
    _require_local_client(request)
    custom_base_url = body.baseUrl.strip()
    custom_api_key = body.apiKey.strip()
    model = body.model.strip() or _current_model()

    # SSRF 止血：自定义 baseUrl 时禁止隐式复用已保存的生产 API Key，
    # 否则会把真实密钥发往调用方指定的任意地址。
    if custom_base_url and not custom_api_key:
        return TestModelConfigResponse(
            ok=False,
            message="使用自定义 Base URL 测试时必须显式提供 API Key，不能复用已保存的密钥。",
            model=model,
            apiKeyPreview="",
        )
    if custom_base_url and not (custom_base_url.startswith("http://") or custom_base_url.startswith("https://")):
        return TestModelConfigResponse(
            ok=False,
            message="baseUrl 必须以 http:// 或 https:// 开头。",
            model=model,
            apiKeyPreview="",
        )

    if custom_base_url and _is_ssrf_target(custom_base_url):
        return TestModelConfigResponse(
            ok=False,
            message="baseUrl 不能指向内网、回环或保留地址。",
            model=model,
            apiKeyPreview="",
        )

    key = custom_api_key or _current_api_key()
    base_url = custom_base_url or _current_base_url()

    if not key or is_placeholder_api_key(key):
        return TestModelConfigResponse(
            ok=False,
            message="缺少 API Key，请先配置。",
            model=model,
            apiKeyPreview="",
        )

    client = LLMClient(api_key=key, base_url=base_url, model=model, timeout_seconds=15)
    try:
        _ = client.complete_text([ChatMessage(role="user", content="Reply with the single word: ok")]).content
        preview = mask_api_key(key)
        return TestModelConfigResponse(ok=True, message="连接成功", model=model, apiKeyPreview=preview)
    except LLMEnvironmentBlockedError as exc:
        # Already carries an actionable Chinese message; pass it through instead of
        # genericizing it into "网络连接失败" so the firewall/permission hint survives.
        return TestModelConfigResponse(ok=False, message=str(exc), model=model, apiKeyPreview="")
    except LLMClientError as exc:
        msg = _safe_error_message(exc)
        return TestModelConfigResponse(ok=False, message=msg, model=model, apiKeyPreview="")


def _is_ssrf_target(url: str) -> bool:
    """Return True if the URL resolves to a private/loopback/link-local address."""
    try:
        parsed = urllib.parse.urlparse(url)
        host = parsed.hostname or ""
        # strip IPv6 brackets
        host = host.strip("[]")
        addr = ipaddress.ip_address(host)
    except ValueError:
        # not a bare IP — resolve hostname
        try:
            host_plain = urllib.parse.urlparse(url).hostname or ""
            resolved = socket.getaddrinfo(host_plain, None, proto=socket.IPPROTO_TCP)
            addrs = [ipaddress.ip_address(r[4][0]) for r in resolved]
        except Exception:
            return False
        return any(a.is_private or a.is_loopback or a.is_link_local or a.is_reserved for a in addrs)
    return addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved


def _safe_error_message(exc: LLMClientError) -> str:
    raw = str(exc).lower()
    if "401" in raw or "unauthorized" in raw or "authentication" in raw or "invalid api key" in raw:
        return "认证失败，请检查 API Key 是否正确。"
    if "403" in raw or "forbidden" in raw:
        return "权限不足，请检查 API Key 权限。"
    if "404" in raw or "model" in raw and "not found" in raw:
        return "模型不可用，请检查模型名称是否正确。"
    if any(x in raw for x in ["network", "connection", "timeout", "url", "socket"]):
        return "网络连接失败，请检查 Base URL 和网络。"
    return "连接失败，请检查配置后重试。"
