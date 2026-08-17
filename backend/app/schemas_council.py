from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class CouncilFlowRequest(BaseModel):
    idea: str = Field(default="")
    prd: str = Field(default="")
    tech_plan: str = Field(default="")
    task: str = Field(default="")
    contextual_memory: str = Field(default="")
    project_id: str | None = Field(default=None)


CouncilInputKind = Literal["idea", "prd", "tech_plan", "task"]


class CouncilRoleOpinion(BaseModel):
    summary: str
    recommendation: str
    risks: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)


class CouncilTaskPlannerOpinion(CouncilRoleOpinion):
    mvp_tasks: list[str] = Field(default_factory=list)


class CouncilJudgeDecision(BaseModel):
    conclusion: str
    disagreements: list[str] = Field(default_factory=list)
    adopted_rationale: str
    rejected_alternatives: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    recommended_order: list[str] = Field(default_factory=list)
    needs_more_information: list[str] = Field(default_factory=list)
    next_action: str


class CouncilTrace(BaseModel):
    execution_mode: str
    role_order: list[str] = Field(default_factory=list)
    prompt_versions: dict[str, str] = Field(default_factory=dict)
    generated_at: str


class CouncilFlowData(BaseModel):
    input_kind: CouncilInputKind
    input_summary: str
    product_owner: CouncilRoleOpinion
    user_advocate: CouncilRoleOpinion
    architect: CouncilRoleOpinion
    task_planner: CouncilTaskPlannerOpinion
    judge: CouncilJudgeDecision
    trace: CouncilTrace
    council_markdown: str
    next_action: str
    history_record_id: str = Field(default="")
