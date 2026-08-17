from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


HistoryRecordType = Literal[
    "idea",
    "idea_asset",
    "task",
    "coding_prompt",
    "review",
    "test_checklist",
    "release_review",
    "tech_plan",
    "product_memory",
    "product_decision",
]

IdeaAssetStatus = Literal["inbox", "reviewing", "ready", "parked"]
TaskRecordStatus = Literal["todo", "in_progress", "done", "blocked"]
MemoryItemStatus = Literal["active", "archived", "stale"]
MemoryScope = Literal["global", "project"]
MemoryCategory = Literal[
    "product_positioning",
    "tech_stack",
    "architecture_rule",
    "api_contract",
    "ui_rule",
    "decision",
    "risk",
    "release_note",
    "todo",
]


class SaveProductMemoryRequest(BaseModel):
    title: str = Field(default="")
    category: MemoryCategory = Field(default="product_positioning")
    content: str = Field(default="")
    tags: list[str] = Field(default_factory=list)
    source_type: str = Field(default="manual")
    source_record_id: str = Field(default="")
    pinned: bool = Field(default=False)
    scope: MemoryScope = Field(default="global")
    project_id: str | None = Field(default=None)


class CreateIdeaAssetRequest(BaseModel):
    title: str = Field(default="")
    description: str = Field(default="")
    status: IdeaAssetStatus = Field(default="inbox")
    project_id: str = Field(default="")


class AppendProductMemoryRequest(BaseModel):
    current_content: str = Field(default="")
    content: str = Field(default="")
    title: str = Field(default="")
    source_record_id: str = Field(default="")


class UpdateTaskStatusRequest(BaseModel):
    status: TaskRecordStatus


class UpdateIdeaAssetStatusRequest(BaseModel):
    status: IdeaAssetStatus


class UpdateProductMemoryItemRequest(BaseModel):
    title: str | None = None
    category: MemoryCategory | None = None
    content: str | None = None
    tags: list[str] | None = None
    pinned: bool | None = None
    status: MemoryItemStatus | None = None
    scope: MemoryScope | None = None


class AppendToProductMemoryItemRequest(BaseModel):
    content: str = Field(default="")
    tags: list[str] = Field(default_factory=list)
    source_type: str = Field(default="manual")
    source_record_id: str = Field(default="")


class MergeProductMemoryItemsRequest(BaseModel):
    item_ids: list[str] = Field(default_factory=list)
    title: str = Field(default="")
    category: MemoryCategory = Field(default="decision")
    tags: list[str] = Field(default_factory=list)
    pinned: bool = Field(default=False)


class AddHistoryToProductMemoryRequest(BaseModel):
    history_record_id: str = Field(default="")
    category: MemoryCategory | None = None
    pinned: bool = Field(default=False)
    scope: MemoryScope = Field(default="global")
    project_id: str | None = Field(default=None)


class HistoryRecordSummary(BaseModel):
    id: str
    type: HistoryRecordType
    title: str
    summary: str = Field(default="")
    status: str
    project_id: str | None = Field(default=None)
    thread_id: str = Field(default="")
    parent_record_id: str | None = Field(default=None)
    history_kind: str = Field(default="")
    created_at: str
    updated_at: str


class HistoryRecordDetail(HistoryRecordSummary):
    source_input: str = Field(default="")
    generated_markdown: str = Field(default="")
    structured_data: dict[str, Any] = Field(default_factory=dict)
    product_memory: str = Field(default="")


class HistoryListResponse(BaseModel):
    items: list[HistoryRecordSummary] = Field(default_factory=list)
    total: int = Field(default=0)
    limit: int = Field(default=0)
    offset: int = Field(default=0)
    has_more: bool = Field(default=False)


class ProductMemoryItemSummary(BaseModel):
    id: str
    title: str
    category: MemoryCategory
    tags: list[str] = Field(default_factory=list)
    source_type: str = Field(default="manual")
    source_record_id: str = Field(default="")
    status: MemoryItemStatus
    pinned: bool = Field(default=False)
    summary: str = Field(default="")
    scope: MemoryScope = Field(default="global")
    project_id: str | None = Field(default=None)
    created_at: str
    updated_at: str


class ProductMemoryItemDetail(ProductMemoryItemSummary):
    content: str
    merged_from_ids: list[str] = Field(default_factory=list)


class ProductMemoryListResponse(BaseModel):
    items: list[ProductMemoryItemSummary] = Field(default_factory=list)
    context_markdown: str = Field(default="")


class MemoryConflictItem(BaseModel):
    id: str
    title: str
    category: MemoryCategory
    summary: str = Field(default="")
    status: MemoryItemStatus
    pinned: bool = Field(default=False)


class MemoryConflictCheckResponse(BaseModel):
    has_conflicts: bool = Field(default=False)
    conflicts: list[MemoryConflictItem] = Field(default_factory=list)
    message: str = Field(default="")


class ProjectResponse(BaseModel):
    id: str
    name: str
    description: str = ""
    status: str = "active"
    created_at: str
    updated_at: str
    repository_path: str = ""


class ProjectListResponse(BaseModel):
    items: list[ProjectResponse] = Field(default_factory=list)


class CreateProjectRequest(BaseModel):
    name: str
    description: str = Field(default="")
    status: str = Field(default="active")
    repository_path: str = Field(default="")


class UpdateProjectRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    status: str | None = None
    repository_path: str | None = None
