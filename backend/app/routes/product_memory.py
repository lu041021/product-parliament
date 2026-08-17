from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query, Request

from ..history_store_common import HistoryRecordHasChildrenError
from ..schemas import (
    AddHistoryToProductMemoryRequest,
    AppendProductMemoryRequest,
    AppendToProductMemoryItemRequest,
    MemoryConflictCheckResponse,
    MemoryConflictItem,
    MergeProductMemoryItemsRequest,
    ProductMemoryItemDetail,
    ProductMemoryItemSummary,
    ProductMemoryListResponse,
    SaveProductMemoryRequest,
    UpdateProductMemoryItemRequest,
)
from .parliament import (
    _extract_markdown_title,
    _get_history_store,
    _memory_content_from_history,
    _validate_non_empty,
)

router = APIRouter(prefix="/api/v1/product-parliament", tags=["product-memory"])


def _product_memory_detail(item) -> dict[str, Any]:
    return ProductMemoryItemDetail.model_validate(item.to_detail()).model_dump()


def _suggest_memory_category(record_type: str) -> str:
    if record_type == "product_decision":
        return "decision"
    if record_type == "release_review":
        return "release_note"
    if record_type == "test_checklist":
        return "todo"
    if record_type == "task":
        return "todo"
    return "product_positioning"


@router.get("/product-memory")
def list_product_memory(
    request: Request,
    category: str | None = Query(default=None),
    status: str | None = Query(default="active"),
    pinned: bool | None = Query(default=None),
    tag: str | None = Query(default=None),
    scope: str | None = Query(default=None),
    project_id: str | None = Query(default=None),
):
    store = _get_history_store(request)
    items = store.list_memory_items(category=category, status=status, pinned=pinned, tag=tag, scope=scope, project_id=project_id)
    return ProductMemoryListResponse(
        items=[ProductMemoryItemSummary.model_validate(item.to_summary()) for item in items],
        context_markdown=store._build_context_markdown([i for i in items if i.status == "active"]),
    ).model_dump()


@router.post("/product-memory")
def create_product_memory_item(request: Request, payload: SaveProductMemoryRequest = Body(...)):
    _validate_non_empty(payload.content, "content")
    store = _get_history_store(request)
    item = store.create_memory_item(
        title=payload.title.strip() or _extract_markdown_title(payload.content, "项目背景"),
        category=payload.category,
        content=payload.content,
        tags=payload.tags,
        source_type=payload.source_type,
        source_record_id=payload.source_record_id,
        pinned=payload.pinned,
        scope=payload.scope,
        project_id=payload.project_id or None,
    )
    return _product_memory_detail(item)


@router.post("/product-memory/append")
def append_product_memory_legacy(request: Request, payload: AppendProductMemoryRequest = Body(...)):
    _validate_non_empty(payload.content, "content")
    store = _get_history_store(request)
    combined = "\n\n".join(part for part in [payload.current_content.strip(), payload.content.strip()] if part)
    item = store.create_memory_item(
        title=payload.title.strip() or _extract_markdown_title(payload.content, "项目背景增量"),
        category="decision",
        content=combined,
        tags=[],
        source_type="history",
        source_record_id=payload.source_record_id,
        pinned=False,
    )
    return _product_memory_detail(item)


@router.post("/product-memory/from-history")
def add_history_to_product_memory(request: Request, payload: AddHistoryToProductMemoryRequest = Body(...)):
    _validate_non_empty(payload.history_record_id, "history_record_id")
    store = _get_history_store(request)
    history_record = store.get_record(payload.history_record_id)
    if history_record is None:
        raise HTTPException(status_code=404, detail="record not found")

    content = _memory_content_from_history(history_record.to_detail())
    if not content.strip():
        raise HTTPException(status_code=400, detail="history record has no memory content")

    # 继承历史记录的 project_id（payload 可覆盖）
    effective_project_id = payload.project_id or history_record.project_id or None
    effective_scope = payload.scope if effective_project_id else "global"

    item = store.create_memory_item(
        title=history_record.title,
        category=payload.category or _suggest_memory_category(history_record.type),
        content=content,
        tags=[],
        source_type=history_record.type,
        source_record_id=history_record.id,
        pinned=payload.pinned,
        scope=effective_scope,
        project_id=effective_project_id,
    )
    return _product_memory_detail(item)


@router.post("/product-memory/merge")
def merge_product_memory_items(request: Request, payload: MergeProductMemoryItemsRequest = Body(...)):
    if len(payload.item_ids) < 2:
        raise HTTPException(status_code=400, detail="at least two item_ids are required")
    store = _get_history_store(request)
    try:
        item = store.merge_memory_items(
            payload.item_ids,
            title=payload.title,
            category=payload.category,
            tags=payload.tags,
            pinned=payload.pinned,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _product_memory_detail(item)


@router.get("/product-memory/{item_id}")
def get_product_memory_item(request: Request, item_id: str):
    store = _get_history_store(request)
    item = store.get_memory_item(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="memory item not found")
    return _product_memory_detail(item)


@router.patch("/product-memory/{item_id}")
def update_product_memory_item(
    request: Request,
    item_id: str,
    payload: UpdateProductMemoryItemRequest = Body(...),
):
    store = _get_history_store(request)
    item = store.update_memory_item(
        item_id,
        title=payload.title,
        category=payload.category,
        content=payload.content,
        tags=payload.tags,
        pinned=payload.pinned,
        status=payload.status,
        scope=payload.scope,
    )
    if item is None:
        raise HTTPException(status_code=404, detail="memory item not found")
    return _product_memory_detail(item)


@router.post("/product-memory/{item_id}/append")
def append_to_product_memory_item(
    request: Request,
    item_id: str,
    payload: AppendToProductMemoryItemRequest = Body(...),
):
    _validate_non_empty(payload.content, "content")
    store = _get_history_store(request)
    item = store.append_to_memory_item(
        item_id,
        content=payload.content,
        tags=payload.tags,
        source_type=payload.source_type,
        source_record_id=payload.source_record_id,
    )
    if item is None:
        raise HTTPException(status_code=404, detail="memory item not found")
    return _product_memory_detail(item)


@router.patch("/product-memory/{item_id}/archive")
def archive_product_memory_item(request: Request, item_id: str):
    store = _get_history_store(request)
    item = store.archive_memory_item(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="memory item not found")
    return _product_memory_detail(item)


@router.delete("/product-memory/{item_id}")
def delete_product_memory_item(request: Request, item_id: str):
    store = _get_history_store(request)
    existing = store.get_memory_item(item_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="memory item not found")
    try:
        store.delete_memory_item(item_id)
    except HistoryRecordHasChildrenError:
        raise HTTPException(status_code=409, detail="cannot delete a history record with child records") from None
    return {"success": True, "id": item_id}


@router.post("/product-memory/check-conflicts")
def check_memory_conflicts(request: Request, payload: SaveProductMemoryRequest = Body(...)):
    store = _get_history_store(request)
    conflicts = store.find_conflicts(
        category=payload.category,
        tags=payload.tags,
        source_record_id=payload.source_record_id,
        title=payload.title,
    )
    items = [
        MemoryConflictItem(
            id=item.id,
            title=item.title,
            category=item.category,  # type: ignore[arg-type]
            summary=item.summary,
            status=item.status,  # type: ignore[arg-type]
            pinned=item.pinned,
        )
        for item in conflicts
    ]
    count = len(items)
    message = f"可能与 {count} 条 Memory 重复或冲突" if count else ""
    return MemoryConflictCheckResponse(has_conflicts=count > 0, conflicts=items, message=message).model_dump()


@router.patch("/product-memory/{item_id}/stale")
def mark_memory_stale(request: Request, item_id: str):
    store = _get_history_store(request)
    item = store.update_memory_item(item_id, status="stale")
    if item is None:
        raise HTTPException(status_code=404, detail="memory item not found")
    return _product_memory_detail(item)
