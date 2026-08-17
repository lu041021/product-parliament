from __future__ import annotations

from pydantic import BaseModel, Field


class FixPromptRequest(BaseModel):
    original_task: str = Field(default="")
    acceptance_criteria: list[str] = Field(default_factory=list)
    diff_summary: str = Field(default="")
    must_fix: list[str] = Field(default_factory=list)


class FixPromptData(BaseModel):
    fix_prompt: str
    next_action: str = Field(default="")


class DeliveryPackageRequest(BaseModel):
    project_id: str | None = Field(default=None)
    history_record_id: str | None = Field(default=None)
    prd_summary: str = Field(default="")
    task: str = Field(default="")
    coding_prompt: str = Field(default="")
    acceptance_criteria: list[str] = Field(default_factory=list)
    review_conclusion: str = Field(default="")
    must_fix: list[str] = Field(default_factory=list)
    qa_checklist: str = Field(default="")
    retrospective: str = Field(default="")
    memory_context: str = Field(default="")


class DeliveryPackageData(BaseModel):
    markdown: str
