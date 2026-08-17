from __future__ import annotations

import json
from urllib.error import HTTPError, URLError

import pytest

from app.llm_client import (
    ChatMessage,
    LLMClient,
    LLMConfigError,
    LLMEnvironmentBlockedError,
    LLMUpstreamError,
    LLMUpstreamTimeoutError,
    extract_json_candidate,
)

def test_extract_json_candidate_from_fenced_block() -> None:
    text = "```json\n{\"title\":\"x\"}\n```"
    assert extract_json_candidate(text) == '{"title":"x"}'


class FakeResponse:
    def __init__(self, raw: bytes) -> None:
        self._raw = raw

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:  # type: ignore[override]
        return None

    def read(self) -> bytes:
        return self._raw


def test_complete_text_returns_message_with_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "choices": [{"message": {"content": "hello"}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }

    def fake_urlopen(request, timeout=None):  # type: ignore[no-untyped-def]
        assert request.full_url.endswith("/chat/completions")
        body = json.loads(request.data.decode("utf-8"))
        assert body["stream"] is False
        return FakeResponse(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr("app.llm_client.urlopen", fake_urlopen)
    client = LLMClient("key", "https://example.com/v1", "model", 10)
    result = client.complete_text([ChatMessage(role="user", content="hi")])
    assert result.content == "hello"
    assert result.usage == {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}


def test_complete_text_accepts_model_override_when_default_model_is_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = {"choices": [{"message": {"content": "hello"}}]}

    def fake_urlopen(request, timeout=None):  # type: ignore[no-untyped-def]
        body = json.loads(request.data.decode("utf-8"))
        assert body["model"] == "bound-model"
        return FakeResponse(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr("app.llm_client.urlopen", fake_urlopen)
    client = LLMClient("key", "https://example.com/v1", "", 10)

    result = client.complete_text(
        [ChatMessage(role="user", content="hi")],
        model_override="bound-model",
    )

    assert result.content == "hello"


def test_complete_text_timeout_override_can_only_shorten(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {"choices": [{"message": {"content": "hello"}}]}
    seen_timeouts: list[float] = []

    def fake_urlopen(request, timeout=None):  # type: ignore[no-untyped-def]
        seen_timeouts.append(timeout)
        return FakeResponse(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr("app.llm_client.urlopen", fake_urlopen)
    client = LLMClient("key", "https://example.com/v1", "model", 60)

    client.complete_text([ChatMessage(role="user", content="hi")], timeout_override=5)
    client.complete_text([ChatMessage(role="user", content="hi")], timeout_override=120)

    assert seen_timeouts == [5, 60]


def test_complete_text_includes_optional_max_tokens_in_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {"choices": [{"message": {"content": "hello"}}]}

    def fake_urlopen(request, timeout=None):  # type: ignore[no-untyped-def]
        body = json.loads(request.data.decode("utf-8"))
        assert body["max_tokens"] == 4096
        return FakeResponse(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr("app.llm_client.urlopen", fake_urlopen)
    client = LLMClient("key", "https://example.com/v1", "model", 60)

    client.complete_text([ChatMessage(role="user", content="hi")], max_tokens=4096)


def test_complete_text_read_timeout_is_classified_separately(monkeypatch: pytest.MonkeyPatch) -> None:
    class TimeoutResponse(FakeResponse):
        def read(self) -> bytes:
            raise TimeoutError("read timed out")

    monkeypatch.setattr("app.llm_client.urlopen", lambda *_args, **_kwargs: TimeoutResponse(b""))
    client = LLMClient("key", "https://example.com/v1", "model", 10)

    with pytest.raises(LLMUpstreamTimeoutError) as excinfo:
        client.complete_text([ChatMessage(role="user", content="hi")])

    assert excinfo.value.stage == "read_timeout"
    assert isinstance(excinfo.value, LLMUpstreamError)


def test_complete_text_missing_usage_is_explicitly_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {"choices": [{"message": {"content": "hello"}}]}

    def fake_urlopen(request, timeout=None):  # type: ignore[no-untyped-def]
        return FakeResponse(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr("app.llm_client.urlopen", fake_urlopen)
    client = LLMClient("key", "https://example.com/v1", "model", 10)
    result = client.complete_text([ChatMessage(role="user", content="hi")])
    assert result.content == "hello"
    assert result.usage is None
    assert result.usage_status == "missing"


def test_complete_text_malformed_usage_is_not_converted_to_zero_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "choices": [{"message": {"content": "hello"}}],
        "usage": {"prompt_tokens": "not-a-number", "total_tokens": None},
    }

    def fake_urlopen(request, timeout=None):  # type: ignore[no-untyped-def]
        return FakeResponse(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr("app.llm_client.urlopen", fake_urlopen)
    client = LLMClient("key", "https://example.com/v1", "model", 10)
    result = client.complete_text([ChatMessage(role="user", content="hi")])
    assert result.content == "hello"
    assert result.usage is None
    assert result.usage_status == "missing"


def test_complete_text_derives_total_only_when_provider_supplies_both_components(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = {
        "choices": [{"message": {"content": "hello"}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }

    monkeypatch.setattr(
        "app.llm_client.urlopen",
        lambda *_args, **_kwargs: FakeResponse(json.dumps(payload).encode("utf-8")),
    )
    result = LLMClient("key", "https://example.com/v1", "model", 10).complete_text(
        [ChatMessage(role="user", content="hi")]
    )

    assert result.usage == {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
    assert result.usage_status == "provider_derived_total"


def test_missing_api_key_raises() -> None:
    client = LLMClient(None, "https://example.com/v1", "model", 10)
    with pytest.raises(LLMConfigError):
        client.complete_text([ChatMessage(role="user", content="hi")])


def test_complete_text_http_error_maps_to_upstream_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_urlopen(request, timeout=None):  # type: ignore[no-untyped-def]
        raise HTTPError(request.full_url, 500, "boom", None, None)

    monkeypatch.setattr("app.llm_client.urlopen", fake_urlopen)
    client = LLMClient("key", "https://example.com/v1", "model", 10)
    with pytest.raises(LLMUpstreamError):
        client.complete_text([ChatMessage(role="user", content="hi")])


def test_complete_text_url_error_maps_to_upstream_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_urlopen(request, timeout=None):  # type: ignore[no-untyped-def]
        raise URLError("network down")

    monkeypatch.setattr("app.llm_client.urlopen", fake_urlopen)
    client = LLMClient("key", "https://example.com/v1", "model", 10)
    with pytest.raises(LLMUpstreamError):
        client.complete_text([ChatMessage(role="user", content="hi")])


class FakeStreamResponse:
    def __init__(self, lines: list[bytes]) -> None:
        self._lines = list(lines)
        self.closed = False

    def readline(self) -> bytes:
        return self._lines.pop(0) if self._lines else b""

    def close(self) -> None:
        self.closed = True


def test_stream_text_yields_content_chunks(monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        b'data: {"choices":[{"delta":{"content":"hel"}}]}\n',
        b'data: {"choices":[{"delta":{"content":"lo"}}]}\n',
        b"data: [DONE]\n",
    ]
    fake_resp = FakeStreamResponse(lines)
    monkeypatch.setattr("app.llm_client.urlopen", lambda *a, **k: fake_resp)
    client = LLMClient("key", "https://example.com/v1", "model", 10)
    chunks = list(client.stream_text([ChatMessage(role="user", content="hi")]))
    assert chunks == ["hel", "lo"]
    assert fake_resp.closed is True


def test_stream_text_upstream_http_error_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_urlopen(request, timeout=None):  # type: ignore[no-untyped-def]
        raise HTTPError(request.full_url, 500, "server error", None, None)

    monkeypatch.setattr("app.llm_client.urlopen", fake_urlopen)
    client = LLMClient("key", "https://example.com/v1", "model", 10)
    with pytest.raises(LLMUpstreamError, match="Upstream HTTP error"):
        list(client.stream_text([ChatMessage(role="user", content="hi")]))


def test_stream_text_connect_error_maps_to_upstream_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_urlopen(request, timeout=None):  # type: ignore[no-untyped-def]
        raise URLError("connection refused")

    monkeypatch.setattr("app.llm_client.urlopen", fake_urlopen)
    client = LLMClient("key", "https://example.com/v1", "model", 10)
    with pytest.raises(LLMUpstreamError, match="Upstream connect error"):
        list(client.stream_text([ChatMessage(role="user", content="hi")]))


def test_stream_text_readline_oserror_with_winerror_string_raises_environment_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class ErrorReadResponse:
        def readline(self) -> bytes:
            raise OSError("[WinError 10013] access denied")

        def close(self) -> None:
            pass

    monkeypatch.setattr("app.llm_client.urlopen", lambda *a, **k: ErrorReadResponse())
    client = LLMClient("key", "https://example.com/v1", "model", 10)
    with pytest.raises(LLMEnvironmentBlockedError):
        list(client.stream_text([ChatMessage(role="user", content="hi")]))


def test_stream_text_request_oserror_with_winerror_string_raises_environment_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_urlopen(request, timeout=None):  # type: ignore[no-untyped-def]
        raise OSError("[WinError 10013] access denied")

    monkeypatch.setattr("app.llm_client.urlopen", fake_urlopen)
    client = LLMClient("key", "https://example.com/v1", "model", 10)
    with pytest.raises(LLMEnvironmentBlockedError):
        list(client.stream_text([ChatMessage(role="user", content="hi")]))


def test_stream_text_winerror_10013_raises_environment_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_urlopen(request, timeout=None):  # type: ignore[no-untyped-def]
        raise OSError(10013, "access denied")

    monkeypatch.setattr("app.llm_client.urlopen", fake_urlopen)
    client = LLMClient("key", "https://example.com/v1", "model", 10)
    with pytest.raises(LLMEnvironmentBlockedError) as excinfo:
        list(client.stream_text([ChatMessage(role="user", content="hi")]))
    assert excinfo.value.stage == "connect"
    assert "防火墙" in str(excinfo.value)


def test_stream_text_readline_winerror_raises_environment_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    class BlockedReadResponse:
        def readline(self) -> bytes:
            raise OSError(10013, "access denied")

        def close(self) -> None:
            pass

    monkeypatch.setattr("app.llm_client.urlopen", lambda *a, **k: BlockedReadResponse())
    client = LLMClient("key", "https://example.com/v1", "model", 10)
    with pytest.raises(LLMEnvironmentBlockedError) as excinfo:
        list(client.stream_text([ChatMessage(role="user", content="hi")]))
    assert excinfo.value.stage == "stream_read"


def test_complete_text_url_error_wrapping_winerror_raises_environment_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_urlopen(request, timeout=None):  # type: ignore[no-untyped-def]
        raise URLError(OSError(10013, "access denied"))

    monkeypatch.setattr("app.llm_client.urlopen", fake_urlopen)
    client = LLMClient("key", "https://example.com/v1", "model", 10)
    with pytest.raises(LLMEnvironmentBlockedError):
        client.complete_text([ChatMessage(role="user", content="hi")])


def test_environment_blocked_is_subclass_of_upstream_error() -> None:
    assert issubclass(LLMEnvironmentBlockedError, LLMUpstreamError)
