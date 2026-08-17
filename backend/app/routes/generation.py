from __future__ import annotations

import logging
import inspect
from collections.abc import Callable, Iterator
from typing import Any

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import JSONResponse

from ..history_store import HistoryStore
from ..llm_client import LLMConfigError, LLMEnvironmentBlockedError, LLMUpstreamError
from ..schemas import (
    CouncilFlowData,
    CouncilFlowRequest,
    IdeaToSpecRequest,
    PrdToTechPlanRequest,
    ReleaseReviewRequest,
    ReviewCodeChangeRequest,
    SpecToTasksRequest,
    TaskToCodingPromptRequest,
    TestChecklistRequest,
)
from ..service import ParliamentService, ParliamentServiceError
from . import parliament as _pm
from .parliament import (
    _enrich_memory,
    _error_envelope,
    _extract_markdown_title,
    _first_non_empty_line,
    _get_history_store,
    _get_service,
    _is_stream_request,
    _stream_response,
    _truncate,
    _validate_any_non_empty,
    _validate_non_empty,
    _validate_non_empty_list,
    _validate_single_council_source,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/product-parliament", tags=["generation"])


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------

def _render_list(items: list[str], empty_text: str) -> str:
    if not items:
        return f"- {empty_text}"
    return "\n".join(f"- {item}" for item in items)


def _build_tasks_markdown(tasks: list[dict[str, Any]]) -> str:
    if not tasks:
        return ""
    blocks: list[str] = []
    for task in tasks:
        title = str(task.get("title", "未命名任务")).strip() or "未命名任务"
        goal = str(task.get("goal", "")).strip()
        affected_files = task.get("affected_files") if isinstance(task.get("affected_files"), list) else []
        acceptance_criteria = (
            task.get("acceptance_criteria") if isinstance(task.get("acceptance_criteria"), list) else []
        )
        blocks.append(
            "\n\n".join(
                [
                    f"## {title}",
                    goal or "暂无任务目标",
                    "### 相关文件",
                    _render_list([str(item) for item in affected_files if str(item).strip()], "暂无"),
                    "### 验收标准",
                    _render_list([str(item) for item in acceptance_criteria if str(item).strip()], "暂无"),
                ]
            )
        )
    return "\n\n".join(blocks)


def _build_product_decision_markdown(data: dict[str, Any]) -> str:
    next_action = str(data.get("next_action", "")).strip() or "继续补充信息并进入下一步"
    mvp_scope = [str(item) for item in data.get("mvp_scope", []) if str(item).strip()]
    out_of_scope = [str(item) for item in data.get("out_of_scope", []) if str(item).strip()]
    risks = [str(item) for item in data.get("risks", []) if str(item).strip()]
    acceptance_criteria = [
        str(item) for item in data.get("acceptance_criteria", []) if str(item).strip()
    ]
    return "\n\n".join(
        [
            "# 产品决策",
            "## 当前建议",
            next_action,
            "## MVP 范围",
            _render_list(mvp_scope, "暂无"),
            "## 暂不做",
            _render_list(out_of_scope, "暂无"),
            "## 验收标准",
            _render_list(acceptance_criteria, "暂无"),
            "## 风险",
            _render_list(risks, "暂无"),
        ]
    )


# ---------------------------------------------------------------------------
# Shared exception mapper for simple generation routes
# ---------------------------------------------------------------------------

def _call_generation(fn: Callable[[], Any], route_name: str) -> Any:
    try:
        return fn()
    except LLMEnvironmentBlockedError as exc:
        return _error_envelope(str(exc), 502, "environment_blocked")
    except LLMUpstreamError as exc:
        return _error_envelope(str(exc), 502, "upstream_error")
    except LLMConfigError as exc:
        return _error_envelope(str(exc), 502, "provider_config_error")
    except ParliamentServiceError as exc:
        code = "parse_error" if "JSON" in str(exc) else "service_error"
        return _error_envelope(str(exc), 502, code)
    except ValueError as exc:
        return _error_envelope(str(exc), 502, "service_error")
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("%s 未分类异常", route_name)
        return _error_envelope(str(exc), 500, "internal_error")


# ---------------------------------------------------------------------------
# council-flow wrapper (slot released on failure; held on success)
# ---------------------------------------------------------------------------

def _call_council_flow(
    service: ParliamentService,
    payload: CouncilFlowRequest,
    stream: bool,
) -> Any | JSONResponse:
    try:
        return service.council_flow(
            payload.idea,
            payload.prd,
            payload.tech_plan,
            payload.task,
            payload.contextual_memory,
            stream=stream,
        )
    except LLMEnvironmentBlockedError as exc:
        _pm._release_heavy_slot()
        return _error_envelope(str(exc), 502, "environment_blocked")
    except LLMUpstreamError as exc:
        _pm._release_heavy_slot()
        return _error_envelope(str(exc), 502, "upstream_error")
    except LLMConfigError as exc:
        _pm._release_heavy_slot()
        return _error_envelope(str(exc), 502, "provider_config_error")
    except (ParliamentServiceError, ValueError) as exc:
        _pm._release_heavy_slot()
        return _error_envelope(str(exc), 502)
    except HTTPException:
        _pm._release_heavy_slot()
        raise
    except Exception as exc:
        _pm._release_heavy_slot()
        return _error_envelope(str(exc), 500)


def _call_review_service(
    service: ParliamentService,
    payload: ReviewCodeChangeRequest,
    product_memory: str,
    stream: bool,
):
    kwargs: dict[str, Any] = {"stream": stream}
    if "product_memory" in inspect.signature(service.review_code_change).parameters:
        kwargs["product_memory"] = product_memory
    return service.review_code_change(
        payload.original_task,
        payload.acceptance_criteria,
        payload.diff_or_code,
        **kwargs,
    )


# ---------------------------------------------------------------------------
# Persist helpers
# ---------------------------------------------------------------------------

def _lineage_ids(payload: Any) -> list[str]:
    values = [getattr(payload, "source_record_id", None), *(getattr(payload, "source_record_ids", []) or [])]
    result: list[str] = []
    for value in values:
        normalized = str(value or "").strip()
        if normalized and normalized not in result:
            result.append(normalized)
    return result


def _parent_record_id(payload: Any) -> str | None:
    explicit = str(getattr(payload, "parent_record_id", None) or "").strip()
    return explicit or (_lineage_ids(payload) or [None])[0]


def _record_payload(
    payload: Any,
    data: dict[str, Any],
    stage: str,
    memory: Any,
) -> dict[str, Any]:
    return {
        "kind": stage,
        "request": payload.model_dump(),
        "response": data,
        "lineage": {
            "source_record_ids": _lineage_ids(payload),
            "parent_record_id": _parent_record_id(payload),
        },
        "memory_usage": {
            "used_memory_ids": list(memory.used_memory_ids),
            "omissions": list(memory.omissions),
        },
    }


def _finalize_record(
    store: HistoryStore,
    record,
    data: dict[str, Any],
    structured_data: dict[str, Any],
    memory: Any,
) -> None:
    data["history_record_id"] = record.id
    data["used_memory_ids"] = list(memory.used_memory_ids)
    data["memory_omissions"] = list(memory.omissions)
    structured_data["response"] = data
    store.update_record(record.id, structured_data=structured_data)


def _persist_idea_history(store: HistoryStore, payload: IdeaToSpecRequest, data: dict[str, Any], memory: Any) -> None:
    title = _extract_markdown_title(
        str(data.get("prd_markdown", "")),
        _truncate(_first_non_empty_line(payload.idea) or "产品想法"),
    )
    summary = str(data.get("next_action", "")).strip() or "已生成 PRD"
    record_payload = _record_payload(payload, data, "idea_to_spec", memory)
    record = store.save_record(
        record_type="idea",
        title=title,
        summary=summary,
        source_input=payload.idea,
        generated_markdown=str(data.get("prd_markdown", "")),
        structured_data=record_payload,
        product_memory=memory.text,
        status="generated",
        project_id=payload.project_id or None,
        parent_record_id=_parent_record_id(payload),
    )
    _finalize_record(store, record, data, record_payload, memory)
    decision_data = dict(data)
    decision_payload = _record_payload(payload, decision_data, "product_decision", memory)
    decision_record = store.save_record(
        record_type="product_decision",
        title=title,
        summary=summary,
        source_input=payload.idea,
        generated_markdown=_build_product_decision_markdown(decision_data),
        structured_data=record_payload,
        product_memory=memory.text,
        status="generated",
        project_id=payload.project_id or None,
        parent_record_id=record.id,
    )
    decision_payload["lineage"]["parent_record_id"] = record.id
    _finalize_record(store, decision_record, decision_data, decision_payload, memory)


def _persist_task_history(store: HistoryStore, payload: SpecToTasksRequest, data: dict[str, Any], memory: Any) -> None:
    tasks = data.get("tasks") if isinstance(data.get("tasks"), list) else []
    task_count = len(tasks)
    first_task_title = ""
    if tasks and isinstance(tasks[0], dict):
        first_task_title = str(tasks[0].get("title", "")).strip()
    title = first_task_title or _extract_markdown_title(payload.prd, "任务拆解")
    summary = f"{task_count} 个任务" if task_count else "已生成任务列表"
    record_payload = _record_payload(payload, data, "spec_to_tasks", memory)
    record = store.save_record(
        record_type="task",
        title=title,
        summary=summary,
        source_input=payload.prd,
        generated_markdown=_build_tasks_markdown([task for task in tasks if isinstance(task, dict)]),
        structured_data=record_payload,
        product_memory=memory.text,
        status="todo",
        project_id=payload.project_id or None,
        parent_record_id=_parent_record_id(payload),
    )
    _finalize_record(store, record, data, record_payload, memory)


def _persist_tech_plan_history(store: HistoryStore, payload: PrdToTechPlanRequest, data: dict[str, Any], memory: Any) -> None:
    title = _extract_markdown_title(
        str(data.get("technical_plan_markdown", "")),
        _truncate(_first_non_empty_line(payload.prd) or "技术方案"),
    )
    summary = str(data.get("next_action", "")).strip() or "已生成技术方案"
    record_payload = _record_payload(payload, data, "prd_to_tech_plan", memory)
    record = store.save_record(
        record_type="tech_plan",
        title=title,
        summary=summary,
        source_input=payload.prd,
        generated_markdown=str(data.get("technical_plan_markdown", "")),
        structured_data=record_payload,
        product_memory=memory.text,
        status="generated",
        project_id=payload.project_id or None,
        parent_record_id=_parent_record_id(payload),
    )
    _finalize_record(store, record, data, record_payload, memory)


def _persist_coding_prompt_history(store: HistoryStore, payload: TaskToCodingPromptRequest, data: dict[str, Any], memory: Any) -> None:
    title = _truncate(_first_non_empty_line(payload.task) or "编码提示词")
    checklist = data.get("checklist") if isinstance(data.get("checklist"), list) else []
    summary = f"{len(checklist)} 条检查清单" if checklist else "已生成编码提示词"
    record_payload = _record_payload(payload, data, "task_to_coding_prompt", memory)
    record = store.save_record(
        record_type="coding_prompt",
        title=title,
        summary=summary,
        source_input=payload.task,
        generated_markdown=str(data.get("coding_prompt", "")),
        structured_data=record_payload,
        product_memory=memory.text,
        status="generated",
        project_id=payload.project_id or None,
        parent_record_id=_parent_record_id(payload),
    )
    _finalize_record(store, record, data, record_payload, memory)


def _persist_review_history(store: HistoryStore, payload: ReviewCodeChangeRequest, data: dict[str, Any], memory: Any) -> None:
    title = _truncate(_first_non_empty_line(payload.original_task) or "代码审查")
    summary = "审查通过" if bool(data.get("passed")) else "审查未通过"
    source_input = "\n\n".join(
        [
            payload.original_task,
            "验收标准：\n" + "\n".join(payload.acceptance_criteria),
            payload.diff_or_code,
        ]
    )
    record_payload = _record_payload(payload, data, "review_code_change", memory)
    record_payload["change_source"] = {
        "kind": payload.diff_source,
        "ref": payload.diff_source_ref.strip(),
    }
    record = store.save_record(
        record_type="review",
        title=title,
        summary=summary,
        source_input=source_input,
        generated_markdown=str(data.get("conclusion", "")),
        structured_data=record_payload,
        product_memory=memory.text,
        status="generated",
        project_id=payload.project_id or None,
        parent_record_id=_parent_record_id(payload),
    )
    _finalize_record(store, record, data, record_payload, memory)


def _persist_test_checklist_history(store: HistoryStore, payload: TestChecklistRequest, data: dict[str, Any], memory: Any) -> None:
    title = payload.feature_name.strip() or _extract_markdown_title(str(data.get("qa_checklist", "")), "测试验收清单")
    manual_steps = data.get("manual_steps") if isinstance(data.get("manual_steps"), list) else []
    summary = f"{len(manual_steps)} 条手动验收步骤" if manual_steps else "已生成测试清单"
    source_input = "\n\n".join(
        part
        for part in [payload.feature_name, payload.prd, payload.tasks, payload.change_summary]
        if part.strip()
    )
    record_payload = _record_payload(payload, data, "test_checklist", memory)
    record = store.save_record(
        record_type="test_checklist",
        title=title,
        summary=summary,
        source_input=source_input,
        generated_markdown=str(data.get("qa_checklist", "")),
        structured_data=record_payload,
        product_memory=memory.text,
        status="generated",
        project_id=payload.project_id or None,
        parent_record_id=_parent_record_id(payload),
    )
    _finalize_record(store, record, data, record_payload, memory)


def _persist_release_review_history(store: HistoryStore, payload: ReleaseReviewRequest, data: dict[str, Any], memory: Any) -> None:
    title = payload.feature_name.strip() or _extract_markdown_title(str(data.get("release_review", "")), "版本复盘")
    next_steps = data.get("next_steps") if isinstance(data.get("next_steps"), list) else []
    summary = f"{len(next_steps)} 个下一步建议" if next_steps else "已生成版本复盘"
    source_input = "\n\n".join(
        part
        for part in [
            payload.feature_name,
            payload.completed_work,
            payload.pending_work,
            payload.known_issues,
            payload.next_suggestions,
            payload.qa_checklist,
            payload.review_summary,
        ]
        if part.strip()
    )
    record_payload = _record_payload(payload, data, "release_review", memory)
    record = store.save_record(
        record_type="release_review",
        title=title,
        summary=summary,
        source_input=source_input,
        generated_markdown=str(data.get("release_review", "")),
        structured_data=record_payload,
        product_memory=memory.text,
        status="generated",
        project_id=payload.project_id or None,
        parent_record_id=_parent_record_id(payload),
    )
    _finalize_record(store, record, data, record_payload, memory)


def _persist_council_history(store: HistoryStore, payload: CouncilFlowRequest, data: dict[str, Any]) -> None:
    input_text = next(
        (value.strip() for value in [payload.idea, payload.prd, payload.tech_plan, payload.task] if value and value.strip()),
        "未命名议会输入",
    )
    judge = data.get("judge") if isinstance(data.get("judge"), dict) else {}
    title = _extract_markdown_title(str(data.get("council_markdown", "")), _truncate(_first_non_empty_line(input_text) or "议会决策"))
    summary = str(judge.get("next_action", "")).strip() or str(judge.get("conclusion", "")).strip() or "已生成议会裁决"
    record = store.save_record(
        record_type="product_decision",
        title=title,
        summary=summary,
        source_input=input_text,
        generated_markdown=str(data.get("council_markdown", "")),
        structured_data={"kind": "council_flow", "request": payload.model_dump(), "response": data},
        product_memory=payload.contextual_memory,
        status="generated",
        project_id=payload.project_id or None,
    )
    data["history_record_id"] = record.id
    store.update_record(
        record.id,
        structured_data={"kind": "council_flow", "request": payload.model_dump(), "response": data},
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/idea-to-spec")
def idea_to_spec(request: Request, payload: IdeaToSpecRequest = Body(...)):
    _validate_non_empty(payload.idea, "idea")
    service = _get_service(request)
    store = _get_history_store(request)
    enriched_memory = _enrich_memory(
        payload.product_memory, store, payload.project_id,
        input_text=payload.idea, category="product_positioning",
    )
    result = _call_generation(
        lambda: service.idea_to_spec(payload.idea, enriched_memory.text, stream=_is_stream_request(request)),
        "idea_to_spec",
    )
    if isinstance(result, JSONResponse):
        return result
    if isinstance(result, Iterator):
        return _stream_response(result, lambda data: _persist_idea_history(store, payload, data, enriched_memory))
    _persist_idea_history(store, payload, result.data, enriched_memory)
    return result.data


@router.post("/prd-to-tech-plan")
def prd_to_tech_plan(request: Request, payload: PrdToTechPlanRequest = Body(...)):
    _validate_non_empty(payload.prd, "prd")
    service = _get_service(request)
    store = _get_history_store(request)
    enriched_memory = _enrich_memory(
        payload.product_memory, store, payload.project_id,
        input_text=payload.prd, category="tech_stack",
    )
    result = _call_generation(
        lambda: service.prd_to_tech_plan(payload.prd, enriched_memory.text, stream=_is_stream_request(request)),
        "prd_to_tech_plan",
    )
    if isinstance(result, JSONResponse):
        return result
    if isinstance(result, Iterator):
        return _stream_response(result, lambda data: _persist_tech_plan_history(store, payload, data, enriched_memory))
    _persist_tech_plan_history(store, payload, result.data, enriched_memory)
    return result.data


@router.post("/spec-to-tasks")
def spec_to_tasks(request: Request, payload: SpecToTasksRequest = Body(...)):
    _validate_non_empty(payload.prd, "prd")
    service = _get_service(request)
    store = _get_history_store(request)
    enriched_memory = _enrich_memory(
        payload.product_memory, store, payload.project_id,
        input_text=payload.prd, category="todo",
    )
    result = _call_generation(
        lambda: service.spec_to_tasks(payload.prd, enriched_memory.text, stream=_is_stream_request(request)),
        "spec_to_tasks",
    )
    if isinstance(result, JSONResponse):
        return result
    if isinstance(result, Iterator):
        return _stream_response(result, lambda data: _persist_task_history(store, payload, data, enriched_memory))
    _persist_task_history(store, payload, result.data, enriched_memory)
    return result.data


@router.post("/task-to-coding-prompt")
def task_to_coding_prompt(request: Request, payload: TaskToCodingPromptRequest = Body(...)):
    _validate_non_empty(payload.task, "task")
    service = _get_service(request)
    store = _get_history_store(request)
    enriched_memory = _enrich_memory(
        payload.product_memory, store, payload.project_id,
        input_text=payload.task, category="api_contract",
    )
    result = _call_generation(
        lambda: service.task_to_coding_prompt(
            payload.task,
            enriched_memory.text,
            payload.related_files,
            stream=_is_stream_request(request),
        ),
        "task_to_coding_prompt",
    )
    if isinstance(result, JSONResponse):
        return result
    if isinstance(result, Iterator):
        return _stream_response(result, lambda data: _persist_coding_prompt_history(store, payload, data, enriched_memory))
    _persist_coding_prompt_history(store, payload, result.data, enriched_memory)
    return result.data


@router.post("/review-code-change")
def review_code_change(request: Request, payload: ReviewCodeChangeRequest = Body(...)):
    _validate_non_empty(payload.original_task, "original_task")
    _validate_non_empty(payload.diff_or_code, "diff_or_code")
    _validate_non_empty_list(payload.acceptance_criteria, "acceptance_criteria")
    service = _get_service(request)
    store = _get_history_store(request)
    enriched_memory = _enrich_memory(
        payload.product_memory, store, payload.project_id,
        input_text=payload.original_task + "\n" + payload.diff_or_code, category="risk",
    )
    result = _call_generation(
        lambda: _call_review_service(
            service, payload, enriched_memory.text, _is_stream_request(request),
        ),
        "review_code_change",
    )
    if isinstance(result, JSONResponse):
        return result
    if isinstance(result, Iterator):
        return _stream_response(result, lambda data: _persist_review_history(store, payload, data, enriched_memory))
    _persist_review_history(store, payload, result.data, enriched_memory)
    return result.data


@router.post("/test-checklist")
def test_checklist(request: Request, payload: TestChecklistRequest = Body(...)):
    _validate_any_non_empty([payload.prd, payload.tasks, payload.change_summary], "checklist context")
    service = _get_service(request)
    store = _get_history_store(request)
    enriched_memory = _enrich_memory(
        payload.product_memory, store, payload.project_id,
        input_text="\n".join([payload.feature_name, payload.prd, payload.tasks, payload.change_summary]),
        category="todo",
    )
    result = _call_generation(
        lambda: service.test_checklist(
            payload.feature_name,
            payload.prd,
            payload.tasks,
            payload.change_summary,
            enriched_memory.text,
            stream=_is_stream_request(request),
        ),
        "test_checklist",
    )
    if isinstance(result, JSONResponse):
        return result
    if isinstance(result, Iterator):
        return _stream_response(result, lambda data: _persist_test_checklist_history(store, payload, data, enriched_memory))
    _persist_test_checklist_history(store, payload, result.data, enriched_memory)
    return result.data


@router.post("/release-review")
def release_review(request: Request, payload: ReleaseReviewRequest = Body(...)):
    _validate_non_empty(payload.feature_name, "feature_name")
    _validate_any_non_empty(
        [
            payload.completed_work,
            payload.pending_work,
            payload.known_issues,
            payload.next_suggestions,
            payload.qa_checklist,
            payload.review_summary,
        ],
        "release review context",
    )
    service = _get_service(request)
    store = _get_history_store(request)
    enriched_memory = _enrich_memory(
        payload.product_memory, store, payload.project_id,
        input_text="\n".join([payload.feature_name, payload.completed_work, payload.pending_work, payload.known_issues]),
        category="release_note",
    )
    result = _call_generation(
        lambda: service.release_review(
            payload.feature_name,
            payload.completed_work,
            payload.pending_work,
            payload.known_issues,
            payload.next_suggestions,
            payload.qa_checklist,
            payload.review_summary,
            enriched_memory.text,
            stream=_is_stream_request(request),
        ),
        "release_review",
    )
    if isinstance(result, JSONResponse):
        return result
    if isinstance(result, Iterator):
        return _stream_response(result, lambda data: _persist_release_review_history(store, payload, data, enriched_memory))
    _persist_release_review_history(store, payload, result.data, enriched_memory)
    return result.data


@router.post("/council-flow")
def council_flow(request: Request, payload: CouncilFlowRequest = Body(...)):
    _validate_single_council_source(payload)
    service = _get_service(request)
    store = _get_history_store(request)

    if not _pm._acquire_heavy_slot():
        return _error_envelope("服务当前繁忙，请稍后重试。", 429, "concurrency_limit")

    result = _call_council_flow(service, payload, _is_stream_request(request))
    if isinstance(result, JSONResponse):
        return result

    if isinstance(result, Iterator):
        def _slotted_stream():
            try:
                yield from result
            finally:
                _pm._release_heavy_slot()
        return _stream_response(_slotted_stream(), lambda data: _persist_council_history(store, payload, data))

    try:
        _persist_council_history(store, payload, result.data)
    finally:
        _pm._release_heavy_slot()
    return CouncilFlowData.model_validate(result.data).model_dump()
