from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Body, HTTPException, Query, Request

from ..history_store import IDEA_ASSET_STATUSES, TASK_RECORD_STATUSES, PROJECT_STATUSES
from ..history_store_common import HistoryRecordHasChildrenError
from ..repository_reader import RepositoryReadError, RepositoryReader
from ..schemas import (
    CreateIdeaAssetRequest,
    CreateProjectRequest,
    HistoryListResponse,
    HistoryRecordDetail,
    HistoryRecordSummary,
    ProjectListResponse,
    ProjectResponse,
    UpdateIdeaAssetStatusRequest,
    UpdateProjectRequest,
    UpdateTaskStatusRequest,
)
from .parliament import (
    _first_non_empty_line,
    _get_history_store,
    _truncate,
    _validate_any_non_empty,
)

router = APIRouter(prefix="/api/v1/product-parliament", tags=["workspace-records"])


@router.get("/projects", response_model=ProjectListResponse)
def list_projects(request: Request) -> ProjectListResponse:
    store = _get_history_store(request)
    items = store.list_projects()
    return ProjectListResponse(items=[ProjectResponse(**p.to_dict()) for p in items])


@router.post("/projects", response_model=ProjectResponse)
def create_project(request: Request, payload: CreateProjectRequest = Body(...)) -> ProjectResponse:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="name is required")
    if payload.status and payload.status not in PROJECT_STATUSES:
        raise HTTPException(status_code=422, detail="invalid project status")
    store = _get_history_store(request)
    project = store.create_project(
        name=name,
        description=payload.description,
        status=payload.status,
        repository_path=payload.repository_path,
    )
    return ProjectResponse(**project.to_dict())


@router.get("/projects/{project_id}", response_model=ProjectResponse)
def get_project(request: Request, project_id: str) -> ProjectResponse:
    store = _get_history_store(request)
    project = store.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="project not found")
    return ProjectResponse(**project.to_dict())


@router.patch("/projects/{project_id}", response_model=ProjectResponse)
def update_project(request: Request, project_id: str, payload: UpdateProjectRequest = Body(...)) -> ProjectResponse:
    store = _get_history_store(request)
    if store.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="project not found")
    if payload.status is not None and payload.status not in PROJECT_STATUSES:
        raise HTTPException(status_code=422, detail="invalid project status")
    project = store.update_project(
        project_id,
        name=payload.name,
        description=payload.description,
        status=payload.status,
        repository_path=payload.repository_path,
    )
    if project is None:
        raise HTTPException(status_code=404, detail="project not found")
    return ProjectResponse(**project.to_dict())


@router.get("/projects/{project_id}/repository")
def read_project_repository(
    request: Request,
    project_id: str,
    file_path: str | None = Query(default=None, max_length=260),
):
    store = _get_history_store(request)
    project = store.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="project not found")
    try:
        return RepositoryReader(project.repository_path).snapshot(
            fetched_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            file_path=file_path,
        )
    except RepositoryReadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/history")
def list_history(
    request: Request,
    limit: int = Query(default=12, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    record_type: str | None = Query(default=None, alias="type"),
    status: str | None = Query(default=None),
    project_id: str | None = Query(default=None),
):
    store = _get_history_store(request)
    records = store.list_records(limit=limit, offset=offset, record_type=record_type, status=status, project_id=project_id)
    total = store.count_records(record_type=record_type, status=status, project_id=project_id)
    payload = HistoryListResponse(
        items=[HistoryRecordSummary.model_validate(record.to_summary()) for record in records],
        total=total,
        limit=limit,
        offset=offset,
        has_more=offset + len(records) < total,
    )
    return payload.model_dump()


@router.get("/history/{record_id}")
def get_history_record(request: Request, record_id: str):
    store = _get_history_store(request)
    record = store.get_record(record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="record not found")
    return HistoryRecordDetail.model_validate(record.to_detail()).model_dump()


@router.delete("/history/{record_id}")
def delete_history_record(request: Request, record_id: str):
    store = _get_history_store(request)
    if store.get_record(record_id) is None:
        raise HTTPException(status_code=404, detail="record not found")
    try:
        store.delete_record(record_id)
    except HistoryRecordHasChildrenError:
        raise HTTPException(status_code=409, detail="cannot delete a history record with child records") from None
    return {"success": True, "id": record_id}


@router.patch("/history/{record_id}/status")
def update_task_status(request: Request, record_id: str, payload: UpdateTaskStatusRequest = Body(...)):
    store = _get_history_store(request)
    record = store.get_record(record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="record not found")
    if record.type != "task":
        raise HTTPException(status_code=400, detail="only task records support status updates")
    if payload.status not in TASK_RECORD_STATUSES:
        raise HTTPException(status_code=400, detail="invalid task status")
    updated = store.update_record_status(record_id, payload.status)
    if updated is None:
        raise HTTPException(status_code=404, detail="record not found")
    return HistoryRecordDetail.model_validate(updated.to_detail()).model_dump()


@router.post("/ideas")
def create_idea_asset(request: Request, payload: CreateIdeaAssetRequest = Body(...)):
    _validate_any_non_empty([payload.title, payload.description], "title_or_description")
    store = _get_history_store(request)
    title = payload.title.strip() or _truncate(_first_non_empty_line(payload.description) or "未命名想法")
    description = payload.description.strip()
    body = "\n\n".join(part for part in [title, description] if part)
    summary = _truncate(description or title)
    record = store.save_record(
        record_type="idea_asset",
        title=title,
        summary=summary,
        source_input=body,
        generated_markdown=body,
        structured_data={"description": description},
        product_memory="",
        status=payload.status,
        project_id=payload.project_id.strip() or None,
    )
    return HistoryRecordDetail.model_validate(record.to_detail()).model_dump()


@router.patch("/ideas/{record_id}/status")
def update_idea_asset_status(request: Request, record_id: str, payload: UpdateIdeaAssetStatusRequest = Body(...)):
    store = _get_history_store(request)
    record = store.get_record(record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="record not found")
    if record.type != "idea_asset":
        raise HTTPException(status_code=400, detail="only idea asset records support status updates")
    if payload.status not in IDEA_ASSET_STATUSES:
        raise HTTPException(status_code=400, detail="invalid idea status")
    updated = store.update_record_status(record_id, payload.status)
    if updated is None:
        raise HTTPException(status_code=404, detail="record not found")
    return HistoryRecordDetail.model_validate(updated.to_detail()).model_dump()
