from __future__ import annotations

from fastapi import APIRouter, Body, HTTPException, Request

from ..schemas import (
    DeliveryPackageData,
    DeliveryPackageRequest,
    FixPromptData,
    FixPromptRequest,
)
from .parliament import _validate_non_empty, _validate_non_empty_list
from .parliament import _get_history_store

router = APIRouter(prefix="/api/v1/product-parliament", tags=["prompt-tools"])


def _history_delivery_payload(records) -> dict[str, object]:
    fields: dict[str, object] = {}
    for record in records:
        structured = record.structured_data if isinstance(record.structured_data, dict) else {}
        request = structured.get("request") if isinstance(structured.get("request"), dict) else {}
        response = structured.get("response") if isinstance(structured.get("response"), dict) else {}
        if record.type == "idea":
            fields["prd_summary"] = "\n".join(record.generated_markdown.splitlines()[:6])
            if isinstance(response.get("acceptance_criteria"), list):
                fields["acceptance_criteria"] = response["acceptance_criteria"]
        elif record.type == "task":
            fields["task"] = record.generated_markdown
        elif record.type == "coding_prompt":
            fields["coding_prompt"] = record.generated_markdown
        elif record.type == "review":
            fields["review_conclusion"] = record.generated_markdown
            if isinstance(response.get("must_fix"), list):
                fields["must_fix"] = response["must_fix"]
        elif record.type == "test_checklist":
            fields["qa_checklist"] = record.generated_markdown
        elif record.type == "release_review":
            fields["retrospective"] = record.generated_markdown
        if record.product_memory.strip():
            fields["memory_context"] = record.product_memory
    return fields


@router.post("/fix-prompt")
def generate_fix_prompt(request: Request, payload: FixPromptRequest = Body(...)):
    _validate_non_empty_list(payload.must_fix, "must_fix")
    _validate_non_empty(payload.original_task, "original_task")

    parts: list[str] = ["# 修复任务"]
    parts.append(f"## 原始任务\n{payload.original_task.strip()}")

    if payload.acceptance_criteria:
        criteria_text = "\n".join(f"- {c}" for c in payload.acceptance_criteria)
        parts.append(f"## 验收标准\n{criteria_text}")

    if payload.diff_summary.strip():
        parts.append(f"## 代码变更摘要\n{payload.diff_summary.strip()}")

    must_fix_text = "\n".join(f"- {item}" for item in payload.must_fix)
    parts.append(f"## 必须修复的问题\n{must_fix_text}")

    parts.append(
        "## 输出要求\n"
        "请针对上方每个「必须修复的问题」给出具体的代码修改方案：\n"
        "- 指出需要修改的文件和位置\n"
        "- 给出修改后的代码片段或伪代码\n"
        "- 说明修改原因，确保不违背原始任务和验收标准"
    )

    fix_prompt = "\n\n".join(parts)
    return FixPromptData(fix_prompt=fix_prompt, next_action="把上方修复提示词粘贴到代码助手，完成后重新运行代码审查。").model_dump()


@router.post("/delivery-package")
def build_delivery_package(request: Request, payload: DeliveryPackageRequest = Body(...)):
    store = _get_history_store(request)
    if payload.history_record_id or payload.project_id:
        try:
            durable = _history_delivery_payload(
                store.list_delivery_records(
                    record_id=payload.history_record_id,
                    project_id=payload.project_id,
                )
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if durable:
            payload = payload.model_copy(update={key: value for key, value in durable.items() if value})

    sections: list[str] = ["# 交付包"]

    if payload.prd_summary.strip():
        sections.append(f"## PRD 摘要\n{payload.prd_summary.strip()}")

    if payload.task.strip():
        sections.append(f"## 当前任务\n{payload.task.strip()}")

    if payload.acceptance_criteria:
        criteria_text = "\n".join(f"- {c}" for c in payload.acceptance_criteria)
        sections.append(f"## 验收标准\n{criteria_text}")

    if payload.coding_prompt.strip():
        sections.append(f"## 编码提示词\n{payload.coding_prompt.strip()}")

    if payload.review_conclusion.strip():
        sections.append(f"## 审查结论\n{payload.review_conclusion.strip()}")

    if payload.must_fix:
        must_fix_text = "\n".join(f"- {item}" for item in payload.must_fix)
        sections.append(f"## 必须修复\n{must_fix_text}")

    if payload.qa_checklist.strip():
        sections.append(f"## 测试清单\n{payload.qa_checklist.strip()}")

    if payload.retrospective.strip():
        sections.append(f"## 复盘结论\n{payload.retrospective.strip()}")

    if payload.memory_context.strip():
        sections.append(f"## 相关 Memory\n{payload.memory_context.strip()}")

    markdown = "\n\n".join(sections)
    return DeliveryPackageData(markdown=markdown).model_dump()
