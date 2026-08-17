from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import time
from typing import Any, Iterator

import anyio
from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from ..history_store import HistoryStore
from ..llm_client import LLMConfigError, LLMEnvironmentBlockedError, LLMUpstreamError
from ..schemas import AgentParliamentData, AgentParliamentRequest
from ..service import (
    BudgetConstraintError,
    InvalidProviderSelectionError,
    ParliamentService,
    ParliamentServiceError,
    RequestBudgetExceededError,
)
from . import parliament as _pm
from .parliament import (
    _build_recent_context,
    _cap_memory,
    _error_envelope,
    _first_non_empty_line,
    _get_history_store,
    _get_service,
    _is_stream_request,
    _stream_response,
    _truncate,
)

router = APIRouter(prefix="/api/v1/product-parliament", tags=["agent-parliament"])

_HEARTBEAT_INTERVAL_SECONDS = 5.0


def _next_stream_event(generator: Iterator) -> tuple[bool, Any]:
    try:
        return True, next(generator)
    except StopIteration:
        return False, None


async def _agent_parliament_stream(request: Request, result: Iterator, on_final) -> Any:
    pending_next: asyncio.Task[tuple[bool, Any]] | None = None
    stream_started_at = time.monotonic()
    stream_started = False
    try:
        while True:
            # One task owns each synchronous next() call. Heartbeats only observe
            # its wait time; they never advance or close the iterator concurrently.
            pending_next = asyncio.create_task(anyio.to_thread.run_sync(_next_stream_event, result))
            disconnected = False
            while not pending_next.done():
                await asyncio.wait({pending_next}, timeout=_HEARTBEAT_INTERVAL_SECONDS)
                if pending_next.done():
                    break
                if await request.is_disconnected():
                    disconnected = True
                    break
                if stream_started:
                    elapsed_ms = int((time.monotonic() - stream_started_at) * 1000)
                    yield _pm._sse_event(
                        "heartbeat",
                        {
                            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                            "elapsed_ms": elapsed_ms,
                        },
                    )

            if disconnected:
                await asyncio.shield(pending_next)
                return

            has_event, event = pending_next.result()
            pending_next = None
            if not has_event or await request.is_disconnected():
                return
            if isinstance(event, _pm.StreamEvent):
                if event.event_type == "final":
                    on_final(event.payload)
                yield _pm._sse_event(event.event_type, event.payload)
                if event.event_type == "start":
                    stream_started = True
                if event.event_type == "final":
                    return
            else:
                yield _pm._sse_event("delta", {"chunk": event})
    except GeneratorExit:
        raise
    except RequestBudgetExceededError as exc:
        yield _pm._sse_event("error", {"success": False, "code": "timeout_error", "error": str(exc)})
    except Exception as exc:
        yield _pm._sse_event("error", {"success": False, "error": str(exc)})
    finally:
        try:
            if pending_next is not None and not pending_next.done():
                await asyncio.shield(pending_next)
            result.close()
        finally:
            _pm._release_heavy_slot()


def _build_evidence_items(input_text: str, contextual_memory: str, store: HistoryStore, project_id: str | None) -> list[dict]:
    """构建结构化证据条目列表，每条带 ID（E1/E2/E3）、来源类型和摘要片段。"""
    items: list[dict] = []

    input_summary = input_text.strip()
    if len(input_summary) > 200:
        input_summary = input_summary[:197].rstrip() + "…"
    if input_summary:
        items.append({"id": "E1", "source_type": "current_input", "label": "当前任务输入", "snippet": input_summary})

    memory = contextual_memory.strip()
    if memory:
        snippet = _cap_memory(memory, 600)
        items.append({"id": "E2", "source_type": "product_memory", "label": "长期约束 / Memory", "snippet": snippet})

    recent = _build_recent_context(store, project_id, limit_per_type=2)
    if recent.strip():
        snippet = recent.strip()
        if len(snippet) > 700:
            snippet = snippet[:697].rstrip() + "…"
        items.append({"id": "E3", "source_type": "recent_history", "label": "近期项目证据", "snippet": snippet})

    return items


def _evidence_items_to_text(items: list[dict]) -> str:
    """把结构化证据条目渲染成 prompt 可读文本，使用 [E1]/[E2]/[E3] 格式方便模型引用。"""
    if not items:
        return ""
    parts = [f"[{item['id']}] {item['label']}\n{item['snippet']}" for item in items]
    combined = "\n\n".join(parts)
    if len(combined) > 1500:
        combined = combined[:1497].rstrip() + "…"
    return combined


def _build_evidence_pack(input_text: str, contextual_memory: str, store: HistoryStore, project_id: str | None) -> str:
    """组装 evidence pack 文本（向后兼容接口，内部委托给 _build_evidence_items）。"""
    items = _build_evidence_items(input_text, contextual_memory, store, project_id)
    return _evidence_items_to_text(items)


def _persist_agent_parliament_history(store: HistoryStore, payload: AgentParliamentRequest, data: dict[str, Any]) -> None:
    title = _truncate(_first_non_empty_line(payload.input_text) or "Agent Parliament 裁决")
    score_total = data.get("final_score", {}).get("total", 0) if isinstance(data.get("final_score"), dict) else 0
    summary = f"总分 {score_total}/50" if score_total else "已生成 Agent Parliament 裁决"
    record = store.save_record(
        record_type="product_decision",
        title=title,
        summary=summary,
        source_input=payload.input_text,
        generated_markdown=str(data.get("parliament_markdown", "")),
        structured_data={"kind": "agent_parliament", "request": payload.model_dump(), "response": data},
        product_memory=payload.contextual_memory,
        status="needs_review" if data.get("result_status") == "needs_review" else "generated",
        project_id=payload.project_id or None,
        parent_record_id=payload.parent_record_id or None,
    )
    data["history_record_id"] = record.id
    store.update_record(
        record.id,
        structured_data={"kind": "agent_parliament", "request": payload.model_dump(), "response": data},
    )


def _call_agent_parliament(
    service: ParliamentService,
    payload: AgentParliamentRequest,
    debate_rounds: int,
    evidence_pack: str,
) -> "dict[str, Any] | JSONResponse":
    try:
        data = service.agent_parliament_run(
            input_kind=payload.input_kind,
            input_text=payload.input_text,
            contextual_memory=payload.contextual_memory,
            models=payload.models,
            debate_rounds=debate_rounds,
            role_models=payload.role_models or None,
            role_providers=payload.role_providers or None,
            evidence_pack=evidence_pack,
            mode="parliament" if payload.codex_brief_mode else payload.mode,
            max_roles=payload.max_roles,
            max_rounds=payload.max_rounds,
        )
    except RequestBudgetExceededError as exc:
        _pm._release_heavy_slot()
        return _error_envelope(str(exc), 504, "timeout_error")
    except BudgetConstraintError as exc:
        _pm._release_heavy_slot()
        raise HTTPException(status_code=400, detail=str(exc))
    except InvalidProviderSelectionError as exc:
        _pm._release_heavy_slot()
        raise HTTPException(status_code=400, detail=str(exc))
    except LLMEnvironmentBlockedError as exc:
        _pm._release_heavy_slot()
        return _error_envelope(str(exc), 502, "environment_blocked")
    except LLMUpstreamError as exc:
        _pm._release_heavy_slot()
        return _error_envelope(str(exc), 502, "upstream_error")
    except LLMConfigError as exc:
        _pm._release_heavy_slot()
        return _error_envelope(str(exc), 502, "provider_config_error")
    except ParliamentServiceError as exc:
        _pm._release_heavy_slot()
        code = "parse_error" if "JSON" in str(exc) else "service_error"
        return _error_envelope(str(exc), 502, code)
    except ValueError as exc:
        _pm._release_heavy_slot()
        return _error_envelope(str(exc), 502, "service_error")
    except HTTPException:
        _pm._release_heavy_slot()
        raise
    except Exception as exc:
        _pm._release_heavy_slot()
        return _error_envelope(str(exc), 500, "internal_error")
    _pm._release_heavy_slot()
    return data


@router.post("/agent-parliament/run", response_model=AgentParliamentData)
def agent_parliament_run(request: Request, payload: AgentParliamentRequest = Body(...)):
    if not payload.input_text.strip():
        raise HTTPException(status_code=400, detail="input_text is required")

    store = _get_history_store(request)
    parent_record_id = (payload.parent_record_id or "").strip()
    if parent_record_id:
        parent = store.get_record(parent_record_id)
        if parent is None:
            raise HTTPException(status_code=404, detail="parent history record not found")
        if parent.project_id != (payload.project_id or None):
            raise HTTPException(status_code=409, detail="parent history record belongs to another project")
        if parent.type != "product_decision" or parent.history_kind != "agent_parliament":
            raise HTTPException(status_code=422, detail="parent history record must be an Agent Parliament record")
        payload.parent_record_id = parent_record_id

    enriched_memory = _pm._enrich_memory(
        payload.contextual_memory,
        store,
        payload.project_id,
        input_text=payload.input_text,
        category="decision",
    )
    payload.contextual_memory = enriched_memory.text

    if not _pm._acquire_heavy_slot():
        return _error_envelope("服务当前繁忙，请稍后重试。", 429, "concurrency_limit")

    service = _get_service(request)
    if not payload.models:
        default_model = str(getattr(getattr(service, "client", None), "model", "") or "default")
        payload.models = [default_model]
    debate_rounds = max(1, min(payload.debate_rounds, 2))
    evidence_items = _build_evidence_items(
        input_text=payload.input_text,
        contextual_memory=payload.contextual_memory,
        store=store,
        project_id=payload.project_id,
    )
    evidence_pack = _evidence_items_to_text(evidence_items)

    def _finalize_agent_parliament_history(data: dict[str, Any]) -> None:
        data["evidence_items"] = evidence_items
        data["used_memory_ids"] = list(enriched_memory.used_memory_ids)
        data["memory_omissions"] = list(enriched_memory.omissions)
        data.setdefault(
            "human_confirmation_reason",
            "验证器未通过或部分角色未完成，需要人工确认结论边界。"
            if data.get("result_status") == "needs_review"
            else "多角色结果仍需人工确认适用范围和下一步动作。",
        )
        _persist_agent_parliament_history(store, payload, data)

    if _is_stream_request(request):
        result = service.agent_parliament_run_stream(
            input_kind=payload.input_kind,
            input_text=payload.input_text,
            contextual_memory=payload.contextual_memory,
            models=payload.models,
            debate_rounds=debate_rounds,
            role_models=payload.role_models or None,
            role_providers=payload.role_providers or None,
            evidence_pack=evidence_pack,
            mode="parliament" if payload.codex_brief_mode else payload.mode,
            max_roles=payload.max_roles,
            max_rounds=payload.max_rounds,
        )

        return StreamingResponse(
            _agent_parliament_stream(request, result, _finalize_agent_parliament_history),
            media_type="text/event-stream",
        )

    result = _call_agent_parliament(service, payload, debate_rounds, evidence_pack)
    if isinstance(result, JSONResponse):
        return result
    result["evidence_items"] = evidence_items
    result["used_memory_ids"] = list(enriched_memory.used_memory_ids)
    result["memory_omissions"] = list(enriched_memory.omissions)
    result.setdefault(
        "human_confirmation_reason",
        "验证器未通过或部分角色未完成，需要人工确认结论边界。"
        if result.get("result_status") == "needs_review"
        else "多角色结果仍需人工确认适用范围和下一步动作。",
    )
    _persist_agent_parliament_history(store, payload, result)
    return AgentParliamentData.model_validate(result).model_dump()
