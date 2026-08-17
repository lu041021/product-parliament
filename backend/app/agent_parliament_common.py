from __future__ import annotations

import os
from typing import Literal

from pydantic import BaseModel
class InvalidProviderSelectionError(ValueError):
    """role_providers 指向未配置的 provider，或指定了 provider 却缺对应 model。"""
# ── Agent Parliament v2 intermediate parse models ─────────────────────────────

class _APConstraintItem(BaseModel):
    id: str = ""
    text: str = ""


class _APClaimItem(BaseModel):
    id: str = ""
    text: str = ""
    constraint_ids: list[str] = []


class _APPlannerResult(BaseModel):
    problem_statement: str = ""
    key_dimensions: list[str] = []
    evaluation_criteria: list[str] = []
    constraints: list[str] = []
    suggested_approach: str = ""
    constraint_items: list[_APConstraintItem] = []


class _APSolverResult(BaseModel):
    summary: str = ""
    proposal: str = ""
    risks: list[str] = []
    confidence: float = 0.0
    constraint_ids: list[str] = []
    claims: list[_APClaimItem] = []


class _APFindingItem(BaseModel):
    id: str = ""
    text: str = ""
    constraint_ids: list[str] = []
    claim_ids: list[str] = []


class _APCriticResult(BaseModel):
    conservative_issues: list[str] = []
    ambitious_issues: list[str] = []
    shared_blind_spots: list[str] = []
    preferred_elements: list[str] = []
    substantive_disagreement: bool = False
    sycophancy_flag: Literal["none", "mild", "strong"] = "none"
    sycophancy_reason: str = ""
    findings: list[_APFindingItem] = []


class _APScoreResult(BaseModel):
    constraint_fit: int = 0
    logic_consistency: int = 0
    user_goal_fit: int = 0
    risk_awareness: int = 0
    executability: int = 0
    total: int = 0


class _APConflictItem(BaseModel):
    point: str = ""
    positions: list[str] = []
    severity: Literal["low", "medium", "high"] = "medium"


class _APConstraintDisposition(BaseModel):
    constraint: str = ""
    status: Literal["adopted", "rejected"] = "adopted"
    action: str = ""
    reason: str = ""


class _APDecisionItem(BaseModel):
    id: str = ""
    status: Literal["adopted", "rejected", "pending"] = "adopted"
    constraint_ids: list[str] = []
    claim_ids: list[str] = []
    finding_ids: list[str] = []
    action: str = ""
    reason: str = ""


class _APJudgeResult(BaseModel):
    final_answer: str = ""
    judge_reasoning: str = ""
    rejected_alternatives: list[str] = []
    next_steps: list[str] = []
    needs_more_information: list[str] = []
    score: _APScoreResult = _APScoreResult()
    conflicts: list[_APConflictItem] = []
    next_action: str = ""
    key_evidence: list[str] = []
    constraint_dispositions: list[_APConstraintDisposition] = []
    decisions: list[_APDecisionItem] = []
    clarifying_questions: list[str] = []
    decision_status: Literal["needs_clarification", "ready_for_codex"] = "ready_for_codex"
    requirements: list[str] = []
    non_goals: list[str] = []
    user_scenarios: list[str] = []
    acceptance_criteria: list[str] = []
    constraints: list[str] = []
    tradeoffs: list[str] = []
    open_questions: list[str] = []
    codex_prompt: str = ""


class _APVerifierResult(BaseModel):
    passed: bool = True
    issues: list[str] = []
    missing_constraints: list[str] = []
    format_warnings: list[str] = []
    citation_gaps: list[str] = []
    structural_errors: list[dict] = []
    verification_status: str = ""


class _APLiteResult(BaseModel):
    """Compact contract used by the default Parliament Lite pipeline."""

    summary: str = ""
    recommendation: str = ""
    risks: list[str] = []
    next_steps: list[str] = []
    evidence: list[str] = []
    final_answer: str = ""
    passed: bool = True
    issues: list[str] = []
    clarifying_questions: list[str] = []
    decision_status: Literal["needs_clarification", "ready_for_codex"] = "ready_for_codex"
    requirements: list[str] = []
    non_goals: list[str] = []
    user_scenarios: list[str] = []
    acceptance_criteria: list[str] = []
    constraints: list[str] = []
    tradeoffs: list[str] = []
    open_questions: list[str] = []
    codex_prompt: str = ""


class BudgetConstraintError(Exception):
    """预算不足以运行任何模式时抛出。"""


class RequestBudgetExceededError(Exception):
    """整体请求预算耗尽时抛出，在路由层映射为 504 timeout_error。"""

    failure_stage = "request_budget_exhausted"


class VerifierBudgetUnavailableError(Exception):
    """Verifier was not started because its reserved budget was unavailable."""

    failure_stage = "verifier_budget_unavailable"


class LiteStructuredOutputError(Exception):
    """A Lite role exhausted its single repair attempt without valid JSON."""

    def __init__(self, message: str, *, raw_text: str = "") -> None:
        self.raw_text = raw_text
        self.failure_stage = "json_parse"
        super().__init__(message)


def _read_positive_seconds(name: str, default: float) -> float:
    value = float(os.environ.get(name, str(default)))
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


# AP overall budget leaves a transport and cleanup buffer before the frontend timeout.
_AP_REQUEST_BUDGET_SECONDS = _read_positive_seconds("AP_REQUEST_BUDGET_SECONDS", 165)
