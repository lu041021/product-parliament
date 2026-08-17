from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AgentParliamentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    input_kind: Literal["idea", "prd", "tech_plan", "task"] = Field(default="idea")
    input_text: str = Field(default="")
    contextual_memory: str = Field(default="")
    models: list[str] = Field(default_factory=list)
    role_models: dict[str, str] = Field(default_factory=dict)
    role_providers: dict[str, str] = Field(default_factory=dict)
    debate_rounds: int = Field(default=1)
    project_id: str | None = Field(default=None)
    parent_record_id: str | None = Field(default=None)
    mode: Literal["auto", "fast", "standard", "risk", "simple", "compare", "parliament"] = Field(default="auto")
    max_roles: int | None = Field(default=None)
    max_rounds: int | None = Field(default=None)
    user_clarifications: list[str] = Field(default_factory=list)
    codex_brief_mode: bool = Field(default=False)


class AgentParliamentPosition(BaseModel):
    role: str
    model: str
    summary: str
    proposal: str
    risks: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0)


class AgentParliamentConflict(BaseModel):
    point: str
    positions: list[str] = Field(default_factory=list)
    severity: Literal["low", "medium", "high"] = Field(default="medium")


class AgentParliamentScore(BaseModel):
    constraint_fit: int = Field(default=0)
    logic_consistency: int = Field(default=0)
    user_goal_fit: int = Field(default=0)
    risk_awareness: int = Field(default=0)
    executability: int = Field(default=0)
    total: int = Field(default=0)


class AgentParliamentVerification(BaseModel):
    passed: bool = Field(default=True)
    issues: list[str] = Field(default_factory=list)
    missing_constraints: list[str] = Field(default_factory=list)
    format_warnings: list[str] = Field(default_factory=list)
    citation_gaps: list[str] = Field(default_factory=list)
    verification_status: str = Field(default="")


class AgentParliamentTrace(BaseModel):
    execution_mode: str
    role_order: list[str] = Field(default_factory=list)
    models: list[str] = Field(default_factory=list)
    role_models: dict[str, str] = Field(default_factory=dict)
    role_providers: dict[str, str] = Field(default_factory=dict)
    per_role_latency: dict[str, int] = Field(default_factory=dict)
    role_max_tokens: dict[str, int] = Field(default_factory=dict)
    prompt_versions: dict[str, str] = Field(default_factory=dict)
    debate_rounds: int = Field(default=1)
    latency_ms: int = Field(default=0)
    generated_at: str
    selected_mode: str = Field(default="parliament")
    requested_mode: str = Field(default="auto")
    route_reason: str = Field(default="")
    budget_applied: dict[str, int] = Field(default_factory=dict)
    downgrade_reason: str = Field(default="")
    convergence_reason: str = Field(default="")
    usage_total: dict[str, int] = Field(default_factory=dict)
    per_role_usage: dict[str, dict[str, int]] = Field(default_factory=dict)
    solver_similarity_signal: Literal["distinct", "close", "near_duplicate"] = Field(default="distinct")
    solver_similarity_reason: str = Field(default="")
    persona_diversity_candidate: bool = Field(default=False)
    persona_diversity_reason: str = Field(default="")
    role_preset: str = Field(default="legacy")
    role_preset_models: dict[str, str] = Field(default_factory=dict)
    transcript_path: str = Field(default="")
    repair_attempted: bool = Field(default=False)


class APConstraintItem(BaseModel):
    id: str = Field(default="")
    text: str = Field(default="")


class APClaimItem(BaseModel):
    id: str = Field(default="")
    text: str = Field(default="")
    constraint_ids: list[str] = Field(default_factory=list)


class APFindingItem(BaseModel):
    id: str = Field(default="")
    text: str = Field(default="")
    constraint_ids: list[str] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)


class APDebatePlanner(BaseModel):
    problem_statement: str = Field(default="")
    key_dimensions: list[str] = Field(default_factory=list)
    evaluation_criteria: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    suggested_approach: str = Field(default="")
    constraint_items: list[APConstraintItem] = Field(default_factory=list)


class APDebateSolver(BaseModel):
    summary: str = Field(default="")
    proposal: str = Field(default="")
    risks: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0)
    constraint_ids: list[str] = Field(default_factory=list)
    claims: list[APClaimItem] = Field(default_factory=list)


class APDebateCritic(BaseModel):
    conservative_issues: list[str] = Field(default_factory=list)
    ambitious_issues: list[str] = Field(default_factory=list)
    shared_blind_spots: list[str] = Field(default_factory=list)
    preferred_elements: list[str] = Field(default_factory=list)
    substantive_disagreement: bool = Field(default=False)
    sycophancy_flag: Literal["none", "mild", "strong"] = Field(default="none")
    sycophancy_reason: str = Field(default="")
    findings: list[APFindingItem] = Field(default_factory=list)


class APDecisionItem(BaseModel):
    id: str = Field(default="")
    status: Literal["adopted", "rejected", "pending"] = Field(default="adopted")
    constraint_ids: list[str] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)
    finding_ids: list[str] = Field(default_factory=list)
    action: str = Field(default="")
    reason: str = Field(default="")


class APDebateJudge(BaseModel):
    final_answer: str = Field(default="")
    judge_reasoning: str = Field(default="")
    rejected_alternatives: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    needs_more_information: list[str] = Field(default_factory=list)
    key_evidence: list[str] = Field(default_factory=list)
    decisions: list[APDecisionItem] = Field(default_factory=list)
    clarifying_questions: list[str] = Field(default_factory=list)
    decision_status: Literal["needs_clarification", "ready_for_codex"] = Field(default="ready_for_codex")
    requirements: list[str] = Field(default_factory=list)
    non_goals: list[str] = Field(default_factory=list)
    user_scenarios: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    tradeoffs: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    codex_prompt: str = Field(default="")


class APDebateVerifier(BaseModel):
    passed: bool = Field(default=True)
    issues: list[str] = Field(default_factory=list)
    missing_constraints: list[str] = Field(default_factory=list)
    format_warnings: list[str] = Field(default_factory=list)
    citation_gaps: list[str] = Field(default_factory=list)
    structural_errors: list[dict] = Field(default_factory=list)
    verification_status: str = Field(default="")


class APStanceShift(BaseModel):
    changed: bool = Field(default=False)
    change_level: Literal["none", "minor", "substantive"] = Field(default="none")
    summary: str = Field(default="")
    proposal_changed: bool = Field(default=False)
    risks_changed: bool = Field(default=False)
    confidence_delta: float = Field(default=0.0)


class APRoundTrace(BaseModel):
    round_number: int = Field(default=1)
    solver_conservative: APDebateSolver = Field(default_factory=APDebateSolver)
    solver_ambitious: APDebateSolver = Field(default_factory=APDebateSolver)
    critic: APDebateCritic = Field(default_factory=APDebateCritic)
    stance_shift_conservative: APStanceShift | None = Field(default=None)
    stance_shift_ambitious: APStanceShift | None = Field(default=None)


class AgentParliamentDebateTrace(BaseModel):
    planner: APDebatePlanner = Field(default_factory=APDebatePlanner)
    solver_conservative: APDebateSolver = Field(default_factory=APDebateSolver)
    solver_ambitious: APDebateSolver = Field(default_factory=APDebateSolver)
    critic: APDebateCritic = Field(default_factory=APDebateCritic)
    judge: APDebateJudge = Field(default_factory=APDebateJudge)
    verifier: APDebateVerifier = Field(default_factory=APDebateVerifier)
    rounds: list[APRoundTrace] = Field(default_factory=list)


class AgentParliamentEvidenceItem(BaseModel):
    id: str
    source_type: str
    label: str
    snippet: str = Field(default="")


class AgentParliamentData(BaseModel):
    input_kind: str
    input_summary: str
    final_answer: str
    final_score: AgentParliamentScore
    positions: list[AgentParliamentPosition] = Field(default_factory=list)
    conflicts: list[AgentParliamentConflict] = Field(default_factory=list)
    judge_reasoning: str
    rejected_alternatives: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    needs_more_information: list[str] = Field(default_factory=list)
    verification: AgentParliamentVerification
    trace: AgentParliamentTrace
    parliament_markdown: str
    next_action: str
    history_record_id: str = Field(default="")
    debate_trace: AgentParliamentDebateTrace = Field(default_factory=AgentParliamentDebateTrace)
    evidence_summary: str = Field(default="")
    evidence_items: list[AgentParliamentEvidenceItem] = Field(default_factory=list)
    result_status: Literal["ok", "needs_review"] = Field(default="ok")
    status: Literal["ok", "needs_review", "error"] = Field(default="ok")
    risks: list[str] = Field(default_factory=list)
    meta: dict[str, object] = Field(default_factory=dict)
    used_memory_ids: list[str] = Field(default_factory=list)
    memory_omissions: list[dict[str, str]] = Field(default_factory=list)
    human_confirmation_reason: str = Field(default="")
    codex_brief: str = Field(default="")
    codex_prompt: str = Field(default="")
    clarifying_questions: list[str] = Field(default_factory=list)
    decision_status: Literal["needs_clarification", "ready_for_codex"] = Field(default="ready_for_codex")
    requirements: list[str] = Field(default_factory=list)
    non_goals: list[str] = Field(default_factory=list)
    user_scenarios: list[str] = Field(default_factory=list)
    acceptance_criteria: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    tradeoffs: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
