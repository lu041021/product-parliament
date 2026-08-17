from __future__ import annotations

from pydantic import BaseModel, Field


class GenerationLineageRequest(BaseModel):
    project_id: str | None = Field(default=None)
    source_record_id: str | None = Field(default=None)
    source_record_ids: list[str] = Field(default_factory=list)
    parent_record_id: str | None = Field(default=None)


class MemoryOmission(BaseModel):
    id: str
    title: str
    reason: str


class GenerationTraceData(BaseModel):
    history_record_id: str = Field(default="")
    used_memory_ids: list[str] = Field(default_factory=list)
    memory_omissions: list[MemoryOmission] = Field(default_factory=list)


class IdeaToSpecRequest(GenerationLineageRequest):
    idea: str = Field(default="")
    product_memory: str = Field(default="")


class PrdToTechPlanRequest(GenerationLineageRequest):
    prd: str = Field(default="")
    product_memory: str = Field(default="")


class SpecToTasksRequest(GenerationLineageRequest):
    prd: str = Field(default="")
    product_memory: str = Field(default="")


class TaskToCodingPromptRequest(GenerationLineageRequest):
    task: str = Field(default="")
    product_memory: str = Field(default="")
    related_files: list[str] = Field(default_factory=list)


class ReviewCodeChangeRequest(GenerationLineageRequest):
    original_task: str = Field(default="")
    acceptance_criteria: list[str] = Field(default_factory=list)
    diff_or_code: str = Field(default="")
    product_memory: str = Field(default="")
    diff_source: str = Field(default="manual_paste")
    diff_source_ref: str = Field(default="")


class TestChecklistRequest(GenerationLineageRequest):
    feature_name: str = Field(default="")
    prd: str = Field(default="")
    tasks: str = Field(default="")
    change_summary: str = Field(default="")
    product_memory: str = Field(default="")


class ReleaseReviewRequest(GenerationLineageRequest):
    feature_name: str = Field(default="")
    completed_work: str = Field(default="")
    pending_work: str = Field(default="")
    known_issues: str = Field(default="")
    next_suggestions: str = Field(default="")
    qa_checklist: str = Field(default="")
    review_summary: str = Field(default="")
    product_memory: str = Field(default="")


class TaskItem(BaseModel):
    id: int
    title: str
    goal: str
    affected_files: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    coding_prompt: str


class IdeaToSpecData(GenerationTraceData):
    prd_markdown: str
    mvp_scope: list[str] = Field(default_factory=list)
    out_of_scope: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    next_action: str


class SpecToTasksData(GenerationTraceData):
    tasks: list[TaskItem] = Field(default_factory=list)
    next_action: str


class TechPlanData(GenerationTraceData):
    technical_plan_markdown: str
    frontend_changes: list[str] = Field(default_factory=list)
    backend_changes: list[str] = Field(default_factory=list)
    data_and_state_changes: list[str] = Field(default_factory=list)
    implementation_risks: list[str] = Field(default_factory=list)
    recommended_order: list[str] = Field(default_factory=list)
    next_action: str


class TaskToCodingPromptData(GenerationTraceData):
    coding_prompt: str
    checklist: list[str] = Field(default_factory=list)
    next_action: str


class ReviewCodeChangeData(GenerationTraceData):
    passed: bool
    conclusion: str
    completed: list[str] = Field(default_factory=list)
    must_fix: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    next_action: str


class TestChecklistData(GenerationTraceData):
    qa_checklist: str
    manual_steps: list[str] = Field(default_factory=list)
    core_paths: list[str] = Field(default_factory=list)
    edge_cases: list[str] = Field(default_factory=list)
    regression_checks: list[str] = Field(default_factory=list)
    next_action: str


class ReleaseReviewData(GenerationTraceData):
    release_review: str
    completed_summary: list[str] = Field(default_factory=list)
    remaining_work: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    memory_items: list[str] = Field(default_factory=list)
    next_action: str
