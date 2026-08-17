export type CardStatus = 'idle' | 'loading' | 'success' | 'empty' | 'error'

export type HistoryRecordType =
  | 'idea'
  | 'idea_asset'
  | 'task'
  | 'coding_prompt'
  | 'review'
  | 'test_checklist'
  | 'release_review'
  | 'tech_plan'
  | 'product_memory'
  | 'product_decision'

export type HistoryMemoryStatus = '已沉淀' | '可沉淀' | '沉淀状态待刷新'

export type IdeaAssetStatus = 'inbox' | 'reviewing' | 'ready' | 'parked'
export type TaskRecordStatus = 'todo' | 'in_progress' | 'done' | 'blocked'
export type ProductMemoryStatus = 'active' | 'archived' | 'stale'
export type ProductMemoryScope = 'global' | 'project'
export type ProductMemoryCategory =
  | 'product_positioning'
  | 'tech_stack'
  | 'architecture_rule'
  | 'api_contract'
  | 'ui_rule'
  | 'decision'
  | 'risk'
  | 'release_note'
  | 'todo'

export interface MemoryOmission {
  id: string
  title: string
  reason: string
}

export interface GenerationTraceData {
  history_record_id?: string
  used_memory_ids?: string[]
  memory_omissions?: MemoryOmission[]
  human_confirmation_reason?: string
}

export interface IdeaToSpecData extends GenerationTraceData {
  prd_markdown: string
  mvp_scope: string[]
  out_of_scope: string[]
  acceptance_criteria: string[]
  risks: string[]
  next_action: string
}

export interface TaskItem {
  id: number
  title: string
  goal: string
  affected_files: string[]
  acceptance_criteria: string[]
  coding_prompt: string
}

export interface SpecToTasksData extends GenerationTraceData {
  tasks: TaskItem[]
  next_action: string
}

export interface TechPlanData extends GenerationTraceData {
  technical_plan_markdown: string
  frontend_changes: string[]
  backend_changes: string[]
  data_and_state_changes: string[]
  implementation_risks: string[]
  recommended_order: string[]
  next_action: string
}

export type CouncilInputKind = 'idea' | 'prd' | 'tech_plan' | 'task'

export interface CouncilRoleOpinion {
  summary: string
  recommendation: string
  risks: string[]
  missing_information: string[]
}

export interface CouncilTaskPlannerOpinion extends CouncilRoleOpinion {
  mvp_tasks: string[]
}

export interface CouncilJudgeDecision {
  conclusion: string
  disagreements: string[]
  adopted_rationale: string
  rejected_alternatives: string[]
  risks: string[]
  next_steps: string[]
  recommended_order: string[]
  needs_more_information: string[]
  next_action: string
}

export interface CouncilTrace {
  execution_mode: string
  role_order: string[]
  prompt_versions: Record<string, string>
  generated_at: string
}

export interface CouncilFlowData {
  input_kind: CouncilInputKind
  input_summary: string
  product_owner: CouncilRoleOpinion
  user_advocate: CouncilRoleOpinion
  architect: CouncilRoleOpinion
  task_planner: CouncilTaskPlannerOpinion
  judge: CouncilJudgeDecision
  trace: CouncilTrace
  council_markdown: string
  next_action: string
  history_record_id: string
}

export interface TaskToCodingPromptData extends GenerationTraceData {
  coding_prompt: string
  checklist: string[]
  next_action: string
}

export interface ReviewCodeChangeData extends GenerationTraceData {
  passed: boolean
  conclusion: string
  completed: string[]
  must_fix: string[]
  suggestions: string[]
  next_action: string
}

export interface TestChecklistData extends GenerationTraceData {
  qa_checklist: string
  manual_steps: string[]
  core_paths: string[]
  edge_cases: string[]
  regression_checks: string[]
  next_action: string
}

export interface ReleaseReviewData extends GenerationTraceData {
  release_review: string
  completed_summary: string[]
  remaining_work: string[]
  risks: string[]
  next_steps: string[]
  memory_items: string[]
  next_action: string
  history_record_id: string
}

export interface CardDraft {
  input: string
  output: string
  nextAction: string
  updatedAt: string
  historyRecordId?: string | null
  usedMemoryIds?: string[]
  memoryOmissions?: MemoryOmission[]
}

export interface GeneratedCardState<T> {
  input: string
  status: CardStatus
  error: string
  markdown: string
  nextAction: string
  data: T | null
  streamText: string
  historyRecordId: string | null
  usedMemoryIds: string[]
  memoryOmissions: MemoryOmission[]
}

export type CardKey = 'idea' | 'council' | 'tech' | 'spec' | 'task' | 'review' | 'qa' | 'release'

export interface WorkPackage {
  projectId: string | null
  ideaId: string | null
  prdMarkdown: string
  techPlanMarkdown: string
  taskId: string | null
  taskInput: string
  codingPrompt: string
  reviewOriginalTask: string
  reviewAcceptanceCriteria: string
  reviewConclusion: string
  releaseMarkdown: string
  updatedAt: string
}

export interface HistoryRecordSummary {
  id: string
  type: HistoryRecordType
  title: string
  summary: string
  status: string
  project_id?: string | null
  thread_id?: string
  parent_record_id?: string | null
  history_kind?: string
  created_at: string
  updated_at: string
}

export interface HistoryRecordDetail extends HistoryRecordSummary {
  source_input: string
  generated_markdown: string
  structured_data: Record<string, unknown>
  product_memory: string
}

export interface HistoryListResponse {
  items: HistoryRecordSummary[]
  total: number
  limit: number
  offset: number
  has_more: boolean
}

export interface ProductMemoryItemSummary {
  id: string
  title: string
  category: ProductMemoryCategory
  tags: string[]
  source_type: string
  source_record_id: string
  status: ProductMemoryStatus
  pinned: boolean
  summary: string
  scope: ProductMemoryScope
  project_id?: string | null
  created_at: string
  updated_at: string
}

export interface ProductMemoryItemDetail extends ProductMemoryItemSummary {
  content: string
  merged_from_ids: string[]
}

export interface ProductMemoryListResponse {
  items: ProductMemoryItemSummary[]
  context_markdown: string
}

export interface MemoryConflictItem {
  id: string
  title: string
  category: ProductMemoryCategory
  summary: string
  status: ProductMemoryStatus
  pinned: boolean
}

export interface MemoryConflictCheckResponse {
  has_conflicts: boolean
  conflicts: MemoryConflictItem[]
  message: string
}

export interface Project {
  id: string
  name: string
  description: string
  status: 'active' | 'paused' | 'archived'
  created_at: string
  updated_at: string
  repository_path: string
}

export interface ProjectListResponse {
  items: Project[]
}

export interface FixPromptData {
  fix_prompt: string
  next_action: string
}

export interface DeliveryPackageData {
  markdown: string
}

export type AgentParliamentInputKind = 'idea' | 'prd' | 'tech_plan' | 'task'

export interface AgentParliamentRequest {
  input_kind: AgentParliamentInputKind
  input_text: string
  contextual_memory: string
  models: string[]
  role_models?: Record<string, string>
  role_providers?: Record<string, string>
  debate_rounds: number
  project_id?: string | null
  parent_record_id?: string | null
  mode?: 'auto' | 'fast' | 'standard' | 'risk' | 'simple' | 'compare' | 'parliament'
  user_clarifications?: string[]
  codex_brief_mode?: boolean
}

export interface AgentParliamentPosition {
  role: string
  model: string
  summary: string
  proposal: string
  risks: string[]
  confidence: number
}

export interface AgentParliamentConflict {
  point: string
  positions: string[]
  severity: 'low' | 'medium' | 'high'
}

export interface AgentParliamentScore {
  constraint_fit: number
  logic_consistency: number
  user_goal_fit: number
  risk_awareness: number
  executability: number
  total: number
}

export interface AgentParliamentVerification {
  passed: boolean
  issues: string[]
  missing_constraints: string[]
  format_warnings: string[]
  citation_gaps: string[]
  verification_status?: string
}

export interface AgentParliamentTrace {
  execution_mode: string
  role_order: string[]
  models: string[]
  role_models: Record<string, string>
  role_providers: Record<string, string>
  per_role_latency: Record<string, number>
  role_max_tokens?: Record<string, number>
  prompt_versions: Record<string, string>
  debate_rounds: number
  latency_ms: number
  generated_at: string
  selected_mode?: string
  requested_mode?: string
  route_reason?: string
  budget_applied?: Record<string, number>
  downgrade_reason?: string
  convergence_reason?: string
  usage_total?: Record<string, number>
  per_role_usage?: Record<string, Record<string, number>>
  solver_similarity_signal?: 'distinct' | 'close' | 'near_duplicate'
  solver_similarity_reason?: string
  persona_diversity_candidate?: boolean
  persona_diversity_reason?: string
  role_preset?: string
  role_preset_models?: Record<string, string>
  transcript_path?: string
  repair_attempted?: boolean
}

export interface AgentParliamentDebateTrace {
  planner?: { problem_statement?: string; key_dimensions?: string[]; evaluation_criteria?: string[]; constraints?: string[]; suggested_approach?: string }
  solver_conservative?: { summary?: string; proposal?: string; risks?: string[]; confidence?: number; constraint_ids?: string[]; claims?: { id?: string; text?: string; constraint_ids?: string[] }[] }
  solver_ambitious?: { summary?: string; proposal?: string; risks?: string[]; confidence?: number; constraint_ids?: string[]; claims?: { id?: string; text?: string; constraint_ids?: string[] }[] }
  critic?: {
    conservative_issues?: string[]
    ambitious_issues?: string[]
    shared_blind_spots?: string[]
    preferred_elements?: string[]
    substantive_disagreement?: boolean
    sycophancy_flag?: 'none' | 'mild' | 'strong'
    sycophancy_reason?: string
    findings?: { id?: string; text?: string; constraint_ids?: string[]; claim_ids?: string[] }[]
  }
  judge?: { final_answer?: string; judge_reasoning?: string; rejected_alternatives?: string[]; next_steps?: string[]; needs_more_information?: string[]; key_evidence?: string[]; decisions?: { id?: string; status?: 'adopted' | 'rejected' | 'pending'; constraint_ids?: string[]; claim_ids?: string[]; finding_ids?: string[]; action?: string; reason?: string }[] }
  verifier?: { passed?: boolean; issues?: string[]; missing_constraints?: string[]; format_warnings?: string[]; citation_gaps?: string[]; structural_errors?: Record<string, unknown>[] }
  rounds?: Array<{
    round_number: number
    solver_conservative?: { summary?: string; proposal?: string; risks?: string[]; confidence?: number; constraint_ids?: string[]; claims?: { id?: string; text?: string; constraint_ids?: string[] }[] }
    solver_ambitious?: { summary?: string; proposal?: string; risks?: string[]; confidence?: number; constraint_ids?: string[]; claims?: { id?: string; text?: string; constraint_ids?: string[] }[] }
    critic?: {
      conservative_issues?: string[]
      ambitious_issues?: string[]
      shared_blind_spots?: string[]
      preferred_elements?: string[]
      substantive_disagreement?: boolean
      sycophancy_flag?: 'none' | 'mild' | 'strong'
      sycophancy_reason?: string
      findings?: { id?: string; text?: string; constraint_ids?: string[]; claim_ids?: string[] }[]
    }
    stance_shift_conservative?: {
      changed: boolean
      change_level: 'none' | 'minor' | 'substantive'
      summary: string
      proposal_changed: boolean
      risks_changed: boolean
      confidence_delta: number
    } | null
    stance_shift_ambitious?: {
      changed: boolean
      change_level: 'none' | 'minor' | 'substantive'
      summary: string
      proposal_changed: boolean
      risks_changed: boolean
      confidence_delta: number
    } | null
  }>
}

export interface AgentParliamentEvidenceItem {
  id: string
  source_type: string
  label: string
  snippet: string
}

export interface AgentParliamentData {
  input_kind: string
  input_summary: string
  final_answer: string
  final_score: AgentParliamentScore
  positions: AgentParliamentPosition[]
  conflicts: AgentParliamentConflict[]
  judge_reasoning: string
  rejected_alternatives: string[]
  next_steps: string[]
  needs_more_information: string[]
  verification: AgentParliamentVerification
  trace: AgentParliamentTrace
  parliament_markdown: string
  next_action: string
  history_record_id: string
  debate_trace?: AgentParliamentDebateTrace
  evidence_summary?: string
  evidence_items?: AgentParliamentEvidenceItem[]
  result_status?: 'ok' | 'needs_review'
  status?: 'ok' | 'needs_review' | 'error'
  risks?: string[]
  meta?: Record<string, unknown>
  used_memory_ids?: string[]
  memory_omissions?: MemoryOmission[]
  human_confirmation_reason?: string
  codex_brief?: string
  codex_prompt?: string
  clarifying_questions?: string[]
  decision_status?: 'needs_clarification' | 'ready_for_codex'
  requirements?: string[]
  non_goals?: string[]
  user_scenarios?: string[]
  acceptance_criteria?: string[]
  constraints?: string[]
  tradeoffs?: string[]
  open_questions?: string[]
}
