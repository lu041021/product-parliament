from __future__ import annotations

import json
import logging
import os
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from ..history_store import HistoryStore, MEMORY_SCOPE_VALUES
from ..schemas import (
    CouncilFlowRequest,
    ProductMemoryItemSummary,
)
from ..config import get_settings
from ..health import build_health_payload
from ..service import ParliamentService, StreamEvent

logger = logging.getLogger(__name__)

# Shared semaphore for heavy multi-role LLM routes (council-flow + agent-parliament/run).
# Prevents concurrent requests from multiplying upstream LLM cost and latency.
# Default 3 — safe for local single-user desktop use; override with PP_HEAVY_CONCURRENCY_LIMIT.
_HEAVY_CONCURRENCY_LIMIT = int(os.environ.get("PP_HEAVY_CONCURRENCY_LIMIT", "3"))
_heavy_sem = threading.Semaphore(_HEAVY_CONCURRENCY_LIMIT)


def _acquire_heavy_slot() -> bool:
    """Non-blocking acquire. Returns False immediately if all slots are taken."""
    return _heavy_sem.acquire(blocking=False)


def _release_heavy_slot() -> None:
    _heavy_sem.release()


router = APIRouter(prefix="/api/v1/product-parliament", tags=["product-parliament"])


@dataclass(frozen=True)
class EnrichedMemory:
    text: str
    used_memory_ids: list[str]
    omissions: list[dict[str, str]]


def _get_service(request: Request) -> ParliamentService:
    service = getattr(request.app.state, "parliament_service", None)
    if service is None:
        raise RuntimeError("Parliament service is not configured")
    return service


def _get_history_store(request: Request) -> HistoryStore:
    store = getattr(request.app.state, "history_store", None)
    if store is None:
        raise RuntimeError("History store is not configured")
    return store


def _is_stream_request(request: Request) -> bool:
    accept = request.headers.get("accept", "")
    return "text/event-stream" in accept.lower()


def _error_envelope(message: str, status_code: int, error_code: str = "internal_error") -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": message, "error_code": error_code})


def _validate_non_empty(value: str | None, field_name: str) -> None:
    if value is None or not value.strip():
        raise HTTPException(status_code=400, detail=f"{field_name} is required")


def _validate_non_empty_list(value: list[str] | None, field_name: str) -> None:
    if value is None or len(value) == 0:
        raise HTTPException(status_code=400, detail=f"{field_name} is required")


def _validate_any_non_empty(values: list[str | None], field_name: str) -> None:
    if not any(value and value.strip() for value in values):
        raise HTTPException(status_code=400, detail=f"{field_name} is required")


def _validate_single_council_source(payload: CouncilFlowRequest) -> None:
    filled = [value for value in [payload.idea, payload.prd, payload.tech_plan, payload.task] if value and value.strip()]
    if not filled:
        raise HTTPException(status_code=400, detail="council input is required")
    if len(filled) > 1:
        raise HTTPException(status_code=400, detail="provide exactly one of idea, prd, tech_plan, task")


def _sse_event(event_type: str, payload: dict[str, Any]) -> str:
    return f"event: {event_type}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _stream_response(generator: Iterator, on_final: Callable[[dict[str, Any]], None] | None = None):
    def event_generator():
        try:
            for chunk in generator:
                if isinstance(chunk, StreamEvent):
                    if chunk.event_type == "final" and on_final is not None:
                        on_final(chunk.payload)
                    yield _sse_event(chunk.event_type, chunk.payload)
                else:
                    yield _sse_event("delta", {"chunk": chunk})
        except Exception as exc:  # pragma: no cover
            yield _sse_event("error", {"success": False, "error": str(exc)})

    return StreamingResponse(event_generator(), media_type="text/event-stream")


def _first_non_empty_line(value: str) -> str:
    for line in value.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return ""


def _trim_hash_prefix(value: str) -> str:
    return value.lstrip("# ").strip()


def _extract_markdown_title(markdown: str, fallback: str) -> str:
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            title = _trim_hash_prefix(stripped)
            if title:
                return title
    first_line = _trim_hash_prefix(_first_non_empty_line(markdown))
    if first_line:
        return first_line[:80]
    return fallback


def _truncate(value: str, limit: int = 90) -> str:
    stripped = value.strip()
    if len(stripped) <= limit:
        return stripped
    return f"{stripped[: limit - 1].rstrip()}..."


def _product_memory_summary(item) -> dict[str, Any]:
    return ProductMemoryItemSummary.model_validate(item.to_summary()).model_dump()


def _memory_content_from_history(record: dict[str, Any]) -> str:
    record_type = str(record.get("type", "")).strip()
    generated_markdown = str(record.get("generated_markdown", "")).strip()
    source_input = str(record.get("source_input", "")).strip()
    structured_data = record.get("structured_data") if isinstance(record.get("structured_data"), dict) else {}

    if record_type == "release_review":
        response = structured_data.get("response") if isinstance(structured_data.get("response"), dict) else {}
        memory_items = response.get("memory_items") if isinstance(response.get("memory_items"), list) else []
        normalized = [str(item).strip() for item in memory_items if str(item).strip()]
        if normalized:
            return "\n".join([f"## 版本复盘沉淀：{record.get('title', '版本复盘')}", *[f"- {item}" for item in normalized]])

    if record_type == "product_decision" and structured_data.get("kind") == "council_flow":
        response = structured_data.get("response") if isinstance(structured_data.get("response"), dict) else {}
        judge = response.get("judge") if isinstance(response.get("judge"), dict) else {}
        conclusion = str(judge.get("conclusion", "")).strip()
        rationale = str(judge.get("adopted_rationale", "")).strip()
        next_steps = judge.get("next_steps") if isinstance(judge.get("next_steps"), list) else []
        normalized_steps = [str(item).strip() for item in next_steps if str(item).strip()]
        blocks = [f"## 议会裁决沉淀：{record.get('title', '产品决策')}"]
        if conclusion:
            blocks.append(conclusion)
        if rationale:
            blocks.append(f"采纳理由：{rationale}")
        if normalized_steps:
            blocks.append("\n".join(["下一步：", *[f"- {item}" for item in normalized_steps]]))
        if len(blocks) > 1:
            return "\n\n".join(blocks)

    if generated_markdown:
        return generated_markdown
    return source_input


def _cap_memory(memory: str, limit: int) -> str:
    if len(memory) <= limit:
        return memory
    return memory[:limit].rstrip() + "\n…[Memory 过长，已截断]"


def _build_recent_context(store: HistoryStore, project_id: str | None, limit_per_type: int = 2) -> str:
    """从最近历史记录里提取简短的产品决策/技术方案/版本复盘摘要，拼成纯文本供 prompt 注入。"""
    blocks: list[str] = []
    for record_type, label in (
        ("product_decision", "产品决策"),
        ("tech_plan", "技术方案"),
        ("release_review", "版本复盘"),
    ):
        records = store.list_records(limit=limit_per_type, record_type=record_type, project_id=project_id)
        for rec in records:
            content = _memory_content_from_history({
                "type": rec.type,
                "title": rec.title,
                "generated_markdown": rec.generated_markdown,
                "source_input": rec.source_input,
                "structured_data": rec.structured_data,
            })
            if not content.strip():
                continue
            trimmed = content.strip()
            if len(trimmed) > 300:
                trimmed = trimmed[:297].rstrip() + "…"
            blocks.append(f"[{label}] {rec.title}\n{trimmed}")
    return "\n\n".join(blocks)


def _enrich_memory(
    base_memory: str,
    store: HistoryStore,
    project_id: str | None,
    *,
    input_text: str = "",
    category: str | None = None,
) -> EnrichedMemory:
    """Select durable Memory first, then append recent project context."""
    selection = store.select_memory_context(
        input_text=input_text,
        project_id=project_id,
        category=category,
    )
    recent = _build_recent_context(store, project_id)
    selected_base = selection.context_markdown.strip()
    base = selected_base or base_memory.strip()
    if not recent.strip():
        text = base if selected_base else (_cap_memory(base, 1200) if len(base) > 1200 else base)
        return EnrichedMemory(text=text, used_memory_ids=selection.used_memory_ids, omissions=selection.omissions)

    capped_base = base if selected_base else _cap_memory(base, 1200)
    if capped_base:
        combined = capped_base + "\n\n--- 近期项目上下文 ---\n" + recent
    else:
        combined = recent
    # The legacy manual-memory fallback keeps its existing cap. Durable Memory
    # selection already applies an explicit item/character policy and is not
    # silently truncated here.
    if not selected_base and len(combined) > 2000:
        combined = combined[:1997].rstrip() + "…"
    return EnrichedMemory(
        text=combined,
        used_memory_ids=selection.used_memory_ids,
        omissions=selection.omissions,
    )


@router.get("/health")
def health() -> dict[str, object]:
    return build_health_payload(get_settings())
