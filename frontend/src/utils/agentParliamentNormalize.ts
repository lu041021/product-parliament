import type { AgentParliamentData, AgentParliamentDebateTrace, AgentParliamentRequest, HistoryRecordDetail } from '../types'
import { normalizeText, normalizeStringList, normalizeNumber, firstMeaningfulLine, uniqueStrings } from './textFormatting'
import { type MemoryDraft, formatMemoryBulletList } from '../memoryHelpers'

export type AgentParliamentUsage = {
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
}
export type ApProgressEntry = {
  eventType: string
  role: string
  roundNumber: number
  payload: Record<string, unknown>
}

























export const AP_KNOWN_ROLES = ['planner', 'solver_conservative', 'solver_ambitious', 'critic', 'judge', 'verifier']

export function parseApModelsInput(input: string): {
  models: string[]
  role_models: Record<string, string>
  role_providers: Record<string, string>
  error?: string
} {
  const lines = input.split('\n').map((l) => l.trim()).filter(Boolean)
  const models: string[] = []
  const role_models: Record<string, string> = {}
  const role_providers: Record<string, string> = {}
  for (const line of lines) {
    const eqIndex = line.indexOf('=')
    if (eqIndex === -1) {
      models.push(line)
      continue
    }
    const role = line.slice(0, eqIndex).trim()
    const rest = line.slice(eqIndex + 1).trim()
    if (!role || !/^\w+$/.test(role)) {
      return { models, role_models, role_providers, error: `角色写法无效：“${line}”` }
    }
    if (!AP_KNOWN_ROLES.includes(role)) {
      return { models, role_models, role_providers, error: `未知角色 “${role}”，可用角色：${AP_KNOWN_ROLES.join('、')}` }
    }
    if (!rest || rest.includes('=')) {
      return { models, role_models, role_providers, error: `角色 “${role}” 缺少 model：“${line}”` }
    }
    const colonIndex = rest.indexOf(':')
    if (colonIndex === -1) {
      role_models[role] = rest
      continue
    }
    const provider = rest.slice(0, colonIndex).trim()
    const model = rest.slice(colonIndex + 1).trim()
    if (!provider) {
      return { models, role_models, role_providers, error: `角色 “${role}” 缺少 provider 名称：“${line}”` }
    }
    if (!model) {
      return { models, role_models, role_providers, error: `角色 “${role}” 缺少 model 名称：“${line}”` }
    }
    role_models[role] = model
    role_providers[role] = provider.toLowerCase()
  }
  return { models, role_models, role_providers }
}



export function normalizeAgentParliamentInputKind(value: unknown): AgentParliamentRequest['input_kind'] {
  return value === 'prd' || value === 'tech_plan' || value === 'task' ? value : 'idea'
}

export function normalizeAgentParliamentDebateRounds(value: unknown): number {
  return Math.trunc(normalizeNumber(value, 1, 1, 2))
}

export function normalizeAgentParliamentPromptVersions(value: unknown): Record<string, string> {
  if (!value || typeof value !== 'object') {
    return {}
  }
  return Object.entries(value).reduce<Record<string, string>>((accumulator, [key, entryValue]) => {
    const normalizedValue = normalizeText(entryValue)
    if (normalizedValue) {
      accumulator[key] = normalizedValue
    }
    return accumulator
  }, {})
}

export function normalizeAgentParliamentUsage(value: unknown): AgentParliamentUsage | undefined {
  if (!value || typeof value !== 'object') {
    return undefined
  }
  const entry = value as Record<string, unknown>
  return {
    prompt_tokens: normalizeNumber(entry.prompt_tokens, 0, 0),
    completion_tokens: normalizeNumber(entry.completion_tokens, 0, 0),
    total_tokens: normalizeNumber(entry.total_tokens, 0, 0),
  }
}

export function normalizeAgentParliamentPerRoleUsage(value: unknown): Record<string, AgentParliamentUsage> {
  if (!value || typeof value !== 'object') {
    return {}
  }
  return Object.fromEntries(
    Object.entries(value as Record<string, unknown>)
      .map(([role, usage]) => [role, normalizeAgentParliamentUsage(usage)] as const)
      .filter((entry): entry is readonly [string, AgentParliamentUsage] => entry[1] !== undefined),
  )
}





export function normalizeAgentParliamentResult(
  record: HistoryRecordDetail,
  request?: Partial<AgentParliamentRequest>,
  response?: Record<string, unknown> | null,
): AgentParliamentData {
  const payload = response && typeof response === 'object' ? response : {}
  const rawScore = payload.final_score && typeof payload.final_score === 'object' ? payload.final_score as Record<string, unknown> : {}
  const rawVerification =
    payload.verification && typeof payload.verification === 'object'
      ? payload.verification as Record<string, unknown>
      : {}
  const rawTrace = payload.trace && typeof payload.trace === 'object' ? payload.trace as Record<string, unknown> : {}
  const debateRounds = normalizeAgentParliamentDebateRounds(rawTrace.debate_rounds ?? request?.debate_rounds)
  const restoredModels = uniqueStrings(
    normalizeStringList(Array.isArray(request?.models) && request.models.length ? request.models : rawTrace.models),
  )
  const roleOrder = uniqueStrings(normalizeStringList(rawTrace.role_order))
  const positions = Array.isArray(payload.positions) ? payload.positions : []
  const conflicts = Array.isArray(payload.conflicts) ? payload.conflicts : []

  return {
    input_kind: normalizeAgentParliamentInputKind(payload.input_kind ?? request?.input_kind),
    input_summary:
      normalizeText(payload.input_summary) ||
      firstMeaningfulLine(String(request?.input_text ?? record.source_input ?? '')) ||
      record.title,
    final_answer: normalizeText(payload.final_answer),
    final_score: {
      constraint_fit: normalizeNumber(rawScore.constraint_fit, 0, 0, 10),
      logic_consistency: normalizeNumber(rawScore.logic_consistency, 0, 0, 10),
      user_goal_fit: normalizeNumber(rawScore.user_goal_fit, 0, 0, 10),
      risk_awareness: normalizeNumber(rawScore.risk_awareness, 0, 0, 10),
      executability: normalizeNumber(rawScore.executability, 0, 0, 10),
      total: normalizeNumber(rawScore.total, 0, 0, 50),
    },
    positions: positions
      .map((entry, index) => {
        const position = entry && typeof entry === 'object' ? entry as Record<string, unknown> : {}
        const summary = normalizeText(position.summary)
        const proposal = normalizeText(position.proposal)
        if (!summary && !proposal) {
          return null
        }
        return {
          role: normalizeText(position.role) || `Role ${index + 1}`,
          model: normalizeText(position.model),
          summary,
          proposal,
          risks: normalizeStringList(position.risks),
          confidence: normalizeNumber(position.confidence, 0, 0, 1),
        }
      })
      .filter((item): item is AgentParliamentData['positions'][number] => item !== null),
    conflicts: conflicts
      .map((entry) => {
        const conflict = entry && typeof entry === 'object' ? entry as Record<string, unknown> : {}
        const point = normalizeText(conflict.point)
        const positionsText = normalizeStringList(conflict.positions)
        if (!point && !positionsText.length) {
          return null
        }
        const severity = conflict.severity === 'high' || conflict.severity === 'medium' ? conflict.severity : 'low'
        return {
          point,
          positions: positionsText,
          severity,
        }
      })
      .filter((item): item is AgentParliamentData['conflicts'][number] => item !== null),
    judge_reasoning: normalizeText(payload.judge_reasoning),
    rejected_alternatives: normalizeStringList(payload.rejected_alternatives),
    next_steps: normalizeStringList(payload.next_steps),
    needs_more_information: normalizeStringList(payload.needs_more_information),
    verification: {
      passed: rawVerification.passed === true,
      issues: normalizeStringList(rawVerification.issues),
      missing_constraints: normalizeStringList(rawVerification.missing_constraints),
      format_warnings: normalizeStringList(rawVerification.format_warnings),
      citation_gaps: normalizeStringList(rawVerification.citation_gaps),
      verification_status: normalizeText(rawVerification.verification_status) || undefined,
    },
    trace: {
      execution_mode: normalizeText(rawTrace.execution_mode) || 'planner_solver_critic_judge_verifier_sequential',
      role_order: roleOrder.length ? roleOrder : ['Planner', 'Solver', 'Critic', 'Judge', 'Verifier'],
      models: restoredModels,
      role_models: (rawTrace.role_models && typeof rawTrace.role_models === 'object')
        ? Object.fromEntries(
            Object.entries(rawTrace.role_models as Record<string, unknown>)
              .map(([k, v]) => [k, normalizeText(v)])
              .filter(([, v]) => v)
          )
        : {},
      role_providers: (rawTrace.role_providers && typeof rawTrace.role_providers === 'object')
        ? Object.fromEntries(
            Object.entries(rawTrace.role_providers as Record<string, unknown>)
              .map(([k, v]) => [k, normalizeText(v)])
              .filter(([, v]) => v)
          )
        : {},
      per_role_latency: (rawTrace.per_role_latency && typeof rawTrace.per_role_latency === 'object')
        ? Object.fromEntries(
            Object.entries(rawTrace.per_role_latency as Record<string, unknown>)
              .map(([k, v]) => [k, normalizeNumber(v, 0, 0)])
              .filter(([, v]) => (v as number) > 0)
          )
        : {},
      role_max_tokens: (rawTrace.role_max_tokens && typeof rawTrace.role_max_tokens === 'object')
        ? Object.fromEntries(
            Object.entries(rawTrace.role_max_tokens as Record<string, unknown>)
              .map(([k, v]) => [k, normalizeNumber(v, 0, 0)])
              .filter(([, v]) => (v as number) > 0)
          )
        : {},
      prompt_versions: normalizeAgentParliamentPromptVersions(rawTrace.prompt_versions),
      debate_rounds: debateRounds,
      latency_ms: normalizeNumber(rawTrace.latency_ms, 0, 0),
      generated_at: normalizeText(rawTrace.generated_at) || record.updated_at,
      selected_mode: normalizeText(rawTrace.selected_mode) || undefined,
      requested_mode: normalizeText(rawTrace.requested_mode) || undefined,
      route_reason: normalizeText(rawTrace.route_reason) || undefined,
      budget_applied: (rawTrace.budget_applied && typeof rawTrace.budget_applied === 'object')
        ? Object.fromEntries(
            Object.entries(rawTrace.budget_applied as Record<string, unknown>)
              .map(([k, v]) => [k, normalizeNumber(v, 0, 0)])
          )
        : undefined,
      downgrade_reason: normalizeText(rawTrace.downgrade_reason) || undefined,
      convergence_reason: normalizeText(rawTrace.convergence_reason) || undefined,
      usage_total: normalizeAgentParliamentUsage(rawTrace.usage_total),
      per_role_usage: normalizeAgentParliamentPerRoleUsage(rawTrace.per_role_usage),
      role_preset: normalizeText(rawTrace.role_preset) || undefined,
      role_preset_models: (rawTrace.role_preset_models && typeof rawTrace.role_preset_models === 'object')
        ? Object.fromEntries(
            Object.entries(rawTrace.role_preset_models as Record<string, unknown>)
              .map(([k, v]) => [k, normalizeText(v)])
              .filter(([, v]) => v)
          )
        : undefined,
      transcript_path: normalizeText(rawTrace.transcript_path) || undefined,
      repair_attempted: rawTrace.repair_attempted === true,
    },
    parliament_markdown: normalizeText(payload.parliament_markdown) || record.generated_markdown,
    next_action: normalizeText(payload.next_action),
    history_record_id: normalizeText(payload.history_record_id) || record.id,
    evidence_summary: normalizeText(payload.evidence_summary),
    evidence_items: Array.isArray(payload.evidence_items)
      ? (payload.evidence_items as Array<Record<string, unknown>>)
          .filter((item): item is Record<string, unknown> => item !== null && typeof item === 'object')
          .map((item) => ({
            id: normalizeText(item.id) || '',
            source_type: normalizeText(item.source_type) || '',
            label: normalizeText(item.label) || '',
            snippet: normalizeText(item.snippet) || '',
          }))
          .filter((item) => item.id)
      : undefined,
    debate_trace: (payload.debate_trace && typeof payload.debate_trace === 'object')
      ? payload.debate_trace as AgentParliamentDebateTrace
      : undefined,
    result_status: payload.result_status === 'needs_review' ? 'needs_review' : 'ok',
    codex_brief: normalizeText(payload.codex_brief) || normalizeText(payload.parliament_markdown) || record.generated_markdown,
    codex_prompt: normalizeText(payload.codex_prompt),
    clarifying_questions: normalizeStringList(payload.clarifying_questions ?? payload.needs_more_information).slice(0, 3),
    decision_status: payload.decision_status === 'needs_clarification'
      || (!payload.decision_status && normalizeStringList(payload.clarifying_questions ?? payload.needs_more_information).length > 0)
      ? 'needs_clarification'
      : 'ready_for_codex',
    requirements: normalizeStringList(payload.requirements),
    non_goals: normalizeStringList(payload.non_goals),
    user_scenarios: normalizeStringList(payload.user_scenarios),
    acceptance_criteria: normalizeStringList(payload.acceptance_criteria),
    constraints: normalizeStringList(payload.constraints),
    tradeoffs: normalizeStringList(payload.tradeoffs),
    open_questions: normalizeStringList(payload.open_questions),
  }
}


export function buildAgentParliamentMemoryDraft(data: AgentParliamentData): MemoryDraft {
  const disagreements = data.conflicts
    .map((conflict) => {
      const sides = conflict.positions.slice(0, 2).join(' / ')
      return [conflict.point, sides].filter(Boolean).join('：')
    })
    .filter(Boolean)
    .slice(0, 4)
  const extractedRisks = uniqueStrings(data.positions.flatMap((position) => position.risks))
  const majorRisks = (extractedRisks.length ? extractedRisks : data.conflicts.map((conflict) => conflict.point))
    .filter(Boolean)
    .slice(0, 4)
  const verificationIssues = uniqueStrings([
    ...data.verification.issues,
    ...data.verification.missing_constraints.map((item) => `缺失约束：${item}`),
    ...data.verification.format_warnings.map((item) => `格式提醒：${item}`),
  ]).slice(0, 4)
  const titleSeed = firstMeaningfulLine(data.final_answer) || firstMeaningfulLine(data.input_summary) || '待确认事项'
  const title = `Agent Parliament 决策：${titleSeed.replace(/^#+\s*/, '').replace(/\s+/g, ' ').slice(0, 24) || '待确认事项'}`

  return {
    title,
    category: 'decision',
    scope: 'project',
    tagsText: '',
    pinned: false,
    content: [
      `## 最终决议\n${data.final_answer || '待补充'}`,
      `## 裁决理由\n${data.judge_reasoning || '待补充'}`,
      ...(data.rejected_alternatives?.length ? [`## 被否决方案\n${formatMemoryBulletList(data.rejected_alternatives, '无')}`] : []),
      `## 主要分歧\n${formatMemoryBulletList(disagreements, '暂无显著分歧')}`,
      `## 主要风险\n${formatMemoryBulletList(majorRisks, '暂无新增风险')}`,
      `## 验证问题\n${formatMemoryBulletList(verificationIssues, data.verification.passed ? '当前验证已通过' : '待补充验证问题')}`,
      ...(data.next_steps?.length ? [`## 下一步\n${formatMemoryBulletList(data.next_steps, '无')}`] : []),
      `## 下一步建议\n${formatMemoryBulletList(data.next_action ? [data.next_action] : [], '带入任务拆解并验证关键风险')}`,
    ].join('\n\n'),
  }
}
