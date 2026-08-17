from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Iterable, Literal
from urllib.error import HTTPError, URLError
from urllib.parse import urlunparse, urlparse
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)


class LLMClientError(RuntimeError):
    pass


class LLMConfigError(LLMClientError):
    pass


class LLMUpstreamError(LLMClientError):
    pass


class LLMUpstreamTimeoutError(LLMUpstreamError):
    """An upstream connection or response read exceeded its timeout."""

    def __init__(self, message: str, *, stage: str) -> None:
        self.stage = stage
        super().__init__(message)


class LLMEnvironmentBlockedError(LLMUpstreamError):
    """Upstream call failed because the local OS/network policy blocked the
    outbound connection (e.g. Windows WinError 10013 / WSAEACCES) rather than
    a code or provider issue. Subclasses LLMUpstreamError so existing
    ``except LLMUpstreamError`` call sites keep working unchanged."""

    def __init__(self, stage: str) -> None:
        self.stage = stage
        self.short_message = "本机网络连接被系统阻止，AI 服务请求无法送达。"
        self.hint = (
            "可能原因：Windows 防火墙或安全软件限制了本应用的出站网络连接。\n"
            "1) 在系统防火墙/安全软件中允许本应用联网\n"
            "2) 以管理员身份重新启动应用后重试\n"
            "3) 若问题持续，请在终端直接启动后端服务对比验证是否仍失败"
        )
        super().__init__(f"{self.short_message}\n{self.hint}")


_ENV_BLOCKED_MARKERS = ("10013", "wsaeacces", "forbidden by its access permissions")


def _is_environment_blocked(exc: BaseException) -> bool:
    if getattr(exc, "winerror", None) == 10013:
        return True
    reason = getattr(exc, "reason", None)
    if isinstance(reason, BaseException) and _is_environment_blocked(reason):
        return True
    return any(marker in str(exc).lower() for marker in _ENV_BLOCKED_MARKERS)


def _is_timeout_error(exc: BaseException) -> bool:
    if isinstance(exc, TimeoutError):
        return True
    reason = getattr(exc, "reason", None)
    return isinstance(reason, BaseException) and _is_timeout_error(reason)


def extract_json_candidate(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        parts = cleaned.split("```")
        if len(parts) >= 3:
            cleaned = parts[1].strip()
            if cleaned.startswith("json"):
                cleaned = cleaned[4:].strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str


UsageStatus = Literal["provider", "provider_derived_total", "missing"]


def _extract_usage(payload: dict[str, object]) -> tuple[dict[str, int] | None, UsageStatus]:
    raw = payload.get("usage")
    if not isinstance(raw, dict):
        return None, "missing"
    prompt_tokens = raw.get("prompt_tokens")
    completion_tokens = raw.get("completion_tokens")
    if (
        not isinstance(prompt_tokens, int)
        or not isinstance(completion_tokens, int)
        or prompt_tokens < 0
        or completion_tokens < 0
    ):
        return None, "missing"
    total_tokens = raw.get("total_tokens")
    if total_tokens is None:
        return {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        }, "provider_derived_total"
    if not isinstance(total_tokens, int) or total_tokens < 0:
        return None, "missing"
    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
    }, "provider"


@dataclass(frozen=True)
class LLMCompletionResult:
    content: str
    usage: dict[str, int] | None
    usage_status: UsageStatus = "provider"
    benchmark_attempt_id: str | None = None


class LLMClient:
    def __init__(
        self,
        api_key: str | None,
        base_url: str,
        model: str,
        timeout_seconds: float = 60,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    def _ensure_config(self, model_override: str | None = None) -> None:
        if not self.api_key:
            raise LLMConfigError("LLM_API_KEY is not configured")
        if not self.base_url:
            raise LLMConfigError("LLM_BASE_URL is not configured")
        if not (model_override or self.model):
            raise LLMConfigError("LLM_MODEL is not configured")

    def _build_payload(
        self,
        messages: Iterable[ChatMessage],
        stream: bool,
        temperature: float,
        model: str | None = None,
        max_tokens: int | None = None,
        response_format: dict[str, object] | None = None,
    ) -> dict[str, object]:
        payload: dict[str, object] = {
            "model": model or self.model,
            "messages": [message.__dict__ for message in messages],
            "temperature": temperature,
            "stream": stream,
        }
        if max_tokens is not None:
            if max_tokens <= 0:
                raise ValueError("max_tokens must be positive")
            payload["max_tokens"] = max_tokens
        if response_format is not None:
            payload["response_format"] = response_format
        return payload

    def _build_url(self) -> str:
        parsed = urlparse(self.base_url)
        if parsed.hostname == "api.deepseek.com" and parsed.path.rstrip("/") == "/v1":
            base_url = urlunparse((parsed.scheme, parsed.netloc, "", "", "", "")).rstrip("/")
            return f"{base_url}/chat/completions"
        return f"{self.base_url}/chat/completions"

    def _build_headers(self, stream: bool) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        if stream:
            headers["Accept"] = "text/event-stream"
        return headers

    def _raise_upstream_error(self, message: str, exc: Exception, stage: str = "connect") -> None:
        logger.error("%s (%s)", message, type(exc).__name__)
        if _is_environment_blocked(exc):
            raise LLMEnvironmentBlockedError(stage) from exc
        if _is_timeout_error(exc):
            raise LLMUpstreamTimeoutError(message, stage=f"{stage}_timeout") from exc
        raise LLMUpstreamError(message) from exc

    def complete_text(
        self,
        messages: list[ChatMessage],
        temperature: float = 0.2,
        model_override: str | None = None,
        timeout_override: float | None = None,
        max_tokens: int | None = None,
        response_format: dict[str, object] | None = None,
    ) -> LLMCompletionResult:
        self._ensure_config(model_override)
        timeout_seconds = self.timeout_seconds
        if timeout_override is not None:
            timeout_seconds = min(timeout_seconds, timeout_override)
            if timeout_seconds <= 0:
                raise ValueError("timeout_override must be positive")
        payload = self._build_payload(
            messages,
            stream=False,
            temperature=temperature,
            model=model_override,
            max_tokens=max_tokens,
            response_format=response_format,
        )
        data = json.dumps(payload).encode("utf-8")
        request = Request(
            self._build_url(),
            data=data,
            headers=self._build_headers(stream=False),
            method="POST",
        )
        try:
            with urlopen(request, timeout=timeout_seconds) as response:
                try:
                    raw = response.read().decode("utf-8")
                except TimeoutError as exc:
                    self._raise_upstream_error("Upstream response read timed out", exc, stage="read")
                except OSError as exc:
                    self._raise_upstream_error(f"Upstream response read error: {exc}", exc, stage="read")
        except HTTPError as exc:
            self._raise_upstream_error(f"Upstream HTTP error: {exc.code}", exc)
        except URLError as exc:
            self._raise_upstream_error(f"Upstream network error: {exc.reason}", exc, stage="connect")
        except TimeoutError as exc:
            self._raise_upstream_error("Upstream connection timed out", exc, stage="connect")
        except OSError as exc:
            self._raise_upstream_error(f"Upstream request error: {exc}", exc, stage="connect")
        payload = json.loads(raw)
        choices = payload.get("choices") or []
        if not choices:
            raise LLMUpstreamError("Upstream response missing choices")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if not isinstance(content, str):
            raise LLMUpstreamError("Upstream response missing message content")
        usage, usage_status = _extract_usage(payload)
        return LLMCompletionResult(content=content, usage=usage, usage_status=usage_status)

    def stream_text(
        self,
        messages: list[ChatMessage],
        temperature: float = 0.2,
        model_override: str | None = None,
    ):
        self._ensure_config(model_override)
        payload = self._build_payload(messages, stream=True, temperature=temperature, model=model_override)
        body = json.dumps(payload).encode("utf-8")
        request = Request(
            self._build_url(),
            data=body,
            headers=self._build_headers(stream=True),
            method="POST",
        )
        try:
            response = urlopen(request, timeout=self.timeout_seconds)
        except HTTPError as exc:
            self._raise_upstream_error(f"Upstream HTTP error: {exc.code}", exc)
        except URLError as exc:
            self._raise_upstream_error(f"Upstream connect error: {exc.reason}", exc, stage="connect")
        except TimeoutError as exc:
            self._raise_upstream_error("Upstream stream connection timed out", exc, stage="connect")
        except OSError as exc:
            self._raise_upstream_error(f"Upstream request error: {exc}", exc, stage="connect")
        try:
            while True:
                line = response.readline()
                if not line:
                    break
                decoded = line.decode("utf-8").strip()
                if not decoded or not decoded.startswith("data:"):
                    continue
                sse_data = decoded.removeprefix("data:").strip()
                if sse_data == "[DONE]":
                    break
                chunk = json.loads(sse_data)
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                content = delta.get("content")
                if isinstance(content, str) and content:
                    yield content
        except TimeoutError as exc:
            self._raise_upstream_error("Upstream stream read timed out", exc, stage="stream_read")
        except OSError as exc:
            self._raise_upstream_error(f"Upstream stream-read error: {exc}", exc, stage="stream_read")
        finally:
            response.close()
