import { useState } from 'react'
import type {
  AgentParliamentData,
  CouncilFlowData,
  AgentParliamentDebateTrace,
  AgentParliamentTrace,
  HistoryMemoryStatus,
  MemoryOmission,
  ProductMemoryCategory,
  ProductMemoryItemSummary,
} from '../types'
import { COUNCIL_ROLE_META, AP_ROLE_META } from '../roleMetadata'

const CATEGORY_LABEL: Record<ProductMemoryCategory, string> = {
  product_positioning: '产品定位',
  tech_stack: '技术栈',
  architecture_rule: '架构规则',
  api_contract: 'API 约定',
  ui_rule: 'UI 规则',
  decision: '产品决策',
  risk: '风险',
  release_note: '发布说明',
  todo: '待办',
}

const IMPACT_TAGS: Record<ProductMemoryCategory, string> = {
  product_positioning: '影响 PRD 边界',
  tech_stack: '影响技术取舍',
  architecture_rule: '影响技术取舍',
  api_contract: '影响编码提示词',
  ui_rule: '影响编码提示词',
  decision: '影响 PRD 边界',
  risk: '影响风险提醒',
  release_note: '影响复盘建议',
  todo: '影响任务验收',
}

function getUniqueImpactTags(items: ProductMemoryItemSummary[]): string[] {
  const tags = new Set<string>()
  items.forEach((item) => {
    const tag = IMPACT_TAGS[item.category]
    if (tag) tags.add(tag)
  })
  return Array.from(tags).slice(0, 3)
}

type AgentParliamentRound = NonNullable<AgentParliamentDebateTrace['rounds']>[number]
type AgentParliamentCritic = NonNullable<AgentParliamentDebateTrace['critic']>
type AgentParliamentStanceShift = NonNullable<AgentParliamentRound['stance_shift_conservative']>
type AgentParliamentSycophancyFlag = NonNullable<AgentParliamentCritic['sycophancy_flag']>
type AgentParliamentUsage = {
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
}

const AP_USAGE_KEYS: Array<keyof AgentParliamentUsage> = ['prompt_tokens', 'completion_tokens', 'total_tokens']

function agentParliamentUsageHasValue(usage: AgentParliamentUsage | undefined): boolean {
  return !!usage && AP_USAGE_KEYS.some((key) => usage[key] > 0)
}

function formatAgentParliamentUsage(usage: AgentParliamentUsage): string {
  return `prompt ${usage.prompt_tokens} · completion ${usage.completion_tokens} · total ${usage.total_tokens}`
}

function agentParliamentRoleLabel(roleKey: string): string {
  const match = /^(.*?)(?:_r(\d+))?$/.exec(roleKey)
  const baseRole = match?.[1] ?? roleKey
  const round = match?.[2]
  const label = AP_ROLE_META[baseRole]?.displayName ?? baseRole
  return round ? `${label} r${round}` : label
}

function didAgentParliamentRoleRun(trace: AgentParliamentTrace, roleKey: 'critic' | 'verifier'): boolean {
  if (trace.selected_mode) {
    return trace.selected_mode === 'parliament'
  }
  const roleOrder = (trace.role_order ?? []).map((role) => role.toLowerCase())
  if (roleOrder.length > 0) {
    return roleOrder.includes(roleKey)
  }
  const latencyKeys = Object.keys(trace.per_role_latency ?? {})
  const usageKeys = Object.keys(trace.per_role_usage ?? {})
  if (latencyKeys.length > 0 || usageKeys.length > 0) {
    const keys = [...latencyKeys, ...usageKeys]
    return roleKey === 'critic'
      ? keys.some((key) => key === 'critic' || key.startsWith('critic_r'))
      : keys.includes('verifier')
  }
  // 无任何参与信号时，宁可当作"已参与"渲染真实（可能为空）的结果，
  // 避免把未来真正执行但结果为空的角色误判为"未参与"。
  return true
}

function agentParliamentShiftLevelLabel(level: AgentParliamentStanceShift['change_level'] | undefined): string {
  if (level === 'substantive') return '实质变化'
  if (level === 'minor') return '轻微调整'
  return '无明显变化'
}

function agentParliamentShiftLevelTone(level: AgentParliamentStanceShift['change_level'] | undefined): string {
  if (level === 'substantive') return 'text-emerald-700'
  if (level === 'minor') return 'text-[var(--pp-warning)]'
  return 'text-ink-400'
}

function agentParliamentDisagreementLabel(value: boolean | undefined): string {
  return value ? '存在实质分歧' : '无实质分歧'
}

function agentParliamentDisagreementTone(value: boolean | undefined): string {
  if (value) return 'text-sky-700'
  return 'text-ink-400'
}

function agentParliamentSycophancyLabel(flag: AgentParliamentSycophancyFlag | undefined): string {
  if (flag === 'strong') return '明显趋同风险'
  if (flag === 'mild') return '轻度趋同风险'
  return '无明显趋同'
}

function agentParliamentSycophancyTone(flag: AgentParliamentSycophancyFlag | undefined): string {
  if (flag === 'strong') return 'text-red-700'
  if (flag === 'mild') return 'text-[var(--pp-warning)]'
  return 'text-emerald-700'
}

function formatConfidenceDelta(delta: number): string {
  const rounded = Math.round(delta * 100) / 100
  return `${rounded > 0 ? '+' : ''}${rounded.toFixed(2)}`
}

type ContextHistoryItem = {
  id: string
  title: string
  typeLabel: string
  summary: string
  status: string
  updatedAt: string
  memoryStatus?: HistoryMemoryStatus
  memoryRelation?: string
}

export type OverviewPayload =
  | { kind: 'brief'; title: string; mvpCount: number; acCount: number; riskCount: number; nextAction: string }
  | { kind: 'task'; taskCount: number; selectedTitle?: string; selectedGoal?: string; acCount: number; nextAction: string }
  | { kind: 'delivery'; hasPrompt: boolean; checklistCount: number; nextAction: string }
  | { kind: 'review'; passed: boolean; conclusion: string; mustFixCount: number; suggestionCount: number; nextAction: string }
  | { kind: 'parliament'; finalAnswer: string; rounds: number; disagreement?: boolean; sycophancy?: string; latencyMs?: number }
  | { kind: 'generic' }

type ContextRailTab = 'overview' | 'constraints' | 'trace' | 'history'

const CONTEXT_RAIL_TABS: Array<{ id: ContextRailTab; label: string }> = [
  { id: 'overview', label: '当前概览' },
  { id: 'constraints', label: '生效约束' },
  { id: 'trace', label: '决策依据' },
  { id: 'history', label: '相关历史' },
]

type ContextRailProps = {
  activeObjectLabel: string
  activeObjectTitle: string
  activeObjectMeta: string
  nextAction: string
  memoryStatusNotice: string
  recentHistory: ContextHistoryItem[]
  recentMemory: ProductMemoryItemSummary[]
  generationMemoryUsage?: { usedMemoryIds: string[]; omissions: MemoryOmission[] }
  selectedMemorySourceSummary: string
  apData: AgentParliamentData | null
  councilData: CouncilFlowData | null
  overviewPayload?: OverviewPayload
  onHistorySelect: (recordId: string) => void
  onHistoryAppend: (recordId: string) => void
  onMemorySelect: (itemId: string) => void
  onOpenHistory: () => void
  onOpenMemory: () => void
  projectName: string
  currentStageName: string
  chainSummary: Array<{ label: string; done: boolean; active: boolean }>
}

export function ContextRail({
  activeObjectLabel,
  activeObjectTitle,
  activeObjectMeta,
  nextAction,
  memoryStatusNotice,
  recentHistory,
  recentMemory,
  generationMemoryUsage,
  selectedMemorySourceSummary,
  apData,
  councilData,
  overviewPayload,
  onHistorySelect,
  onHistoryAppend,
  onMemorySelect,
  onOpenHistory,
  onOpenMemory,
  projectName,
  currentStageName,
  chainSummary,
}: ContextRailProps) {
  const [activeTab, setActiveTab] = useState<ContextRailTab>('overview')
  const [showExtendedRail, setShowExtendedRail] = useState(false)
  const isParliamentLite = overviewPayload?.kind === 'parliament'
  const selectedTab = isParliamentLite && !showExtendedRail ? 'overview' : activeTab
  const activeMemories = recentMemory.filter((m) => {
    if (m.status !== 'active') return false
    if (!generationMemoryUsage) return true
    return generationMemoryUsage.usedMemoryIds.includes(m.id)
  })
  const omittedMemories = generationMemoryUsage?.omissions ?? []
  const impactTags = getUniqueImpactTags(activeMemories)

  return (
    <div className="flex h-full flex-col text-[13px]">
      {/* Inspector header — professional, tool-grade */}
      <div className="flex items-center justify-between border-b border-[var(--pp-border)] px-3 py-2">
        <span className="text-[10px] font-semibold uppercase tracking-[0.18em] text-ink-300">链路上下文</span>
        <span className="text-[10px] text-ink-200 truncate max-w-[140px]">{activeObjectLabel || '—'}</span>
      </div>

      {isParliamentLite && !showExtendedRail ? (
        <>
          <button
            type="button"
            onClick={() => setShowExtendedRail(true)}
            className="border-b border-[var(--pp-border)] px-3 py-2 text-left text-[11px] text-ink-500 hover:text-ink-800"
          >
            查看上下文详情
          </button>
          <button
            type="button"
            data-testid="context-rail-tab-trace"
            onClick={() => {
              setShowExtendedRail(true)
              setActiveTab('trace')
            }}
            className="sr-only"
          >
            决策依据
          </button>
        </>
      ) : (
        <div className="pp-tab-bar px-1">
          {CONTEXT_RAIL_TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              data-testid={`context-rail-tab-${tab.id}`}
              onClick={() => setActiveTab(tab.id)}
              className={`pp-tab-item px-2 ${selectedTab === tab.id ? 'active' : ''}`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      )}

      <div className="pp-scrollbar min-h-0 flex-1 overflow-auto">

        {selectedTab === 'overview' ? (
          <>
            {/* ── 当前概览 ── */}
            <div className="border-b border-[var(--pp-border)] px-3 py-2.5">
              <div className="pp-irow">
                <span className="pp-ikey">对象</span>
                <span className="pp-ival font-medium text-ink-800 leading-[1.4]">{activeObjectTitle}</span>
              </div>
              <div className="pp-irow">
                <span className="pp-ikey">类型</span>
                <span className="pp-ival">{activeObjectLabel || '—'}</span>
              </div>
              {activeObjectMeta ? (
                <div className="pp-irow">
                  <span className="pp-ikey">状态</span>
                  <span className="pp-ival pp-mono">{activeObjectMeta}</span>
                </div>
              ) : null}
              {nextAction ? (
                <div className="mt-1.5 text-[11px] leading-[1.5] text-ink-400">{nextAction}</div>
              ) : null}
            </div>

            {/* ── 当前项目 ── */}
            <div className="border-b border-[var(--pp-border)] px-3 py-2.5">
              <div className="pp-section-header mb-2">当前项目</div>
              {projectName ? (
                <div className="pp-irow">
                  <span className="pp-ikey">项目</span>
                  <span className="pp-ival font-medium text-ink-700">{projectName}</span>
                </div>
              ) : (
                <div className="text-[11px] text-ink-300">尚未选择项目</div>
              )}
            </div>

            {/* ── 当前阶段 ── */}
            <div className="border-b border-[var(--pp-border)] px-3 py-2.5">
              <div className="pp-section-header mb-2">当前阶段</div>
              <div className="pp-irow">
                <span className="pp-ikey">阶段</span>
                <span className="pp-ival font-medium text-ink-700">{currentStageName || '—'}</span>
              </div>
              {overviewPayload && overviewPayload.kind !== 'generic' ? (
                <div className="mt-1.5 space-y-0.5">
                  {overviewPayload.kind === 'brief' ? (
                    <>
                      {overviewPayload.mvpCount > 0 ? <div className="pp-irow"><span className="pp-ikey">MVP</span><span className="pp-ival">{overviewPayload.mvpCount} 项</span></div> : null}
                      {overviewPayload.acCount > 0 ? <div className="pp-irow"><span className="pp-ikey">验收</span><span className="pp-ival">{overviewPayload.acCount} 条</span></div> : null}
                      {overviewPayload.riskCount > 0 ? <div className="pp-irow"><span className="pp-ikey">风险</span><span className="pp-ival">{overviewPayload.riskCount} 项</span></div> : null}
                    </>
                  ) : overviewPayload.kind === 'task' ? (
                    <>
                      <div className="pp-irow"><span className="pp-ikey">任务数</span><span className="pp-ival">{overviewPayload.taskCount} 个</span></div>
                      {overviewPayload.selectedTitle ? <div className="pp-irow"><span className="pp-ikey">选中</span><span className="pp-ival font-medium text-ink-700">{overviewPayload.selectedTitle}</span></div> : null}
                    </>
                  ) : overviewPayload.kind === 'review' ? (
                    <>
                      <div className="pp-irow"><span className="pp-ikey">裁决</span><span className={`pp-ival font-semibold ${overviewPayload.passed ? 'text-green-700' : 'text-red-600'}`}>{overviewPayload.passed ? '通过' : '未通过'}</span></div>
                      {overviewPayload.mustFixCount > 0 ? <div className="pp-irow"><span className="pp-ikey">必须修</span><span className="pp-ival text-red-600">{overviewPayload.mustFixCount} 项</span></div> : null}
                    </>
                  ) : overviewPayload.kind === 'parliament' ? (
                    <>
                      <div className="pp-irow"><span className="pp-ikey">轮次</span><span className="pp-ival">{overviewPayload.rounds}</span></div>
                      {typeof overviewPayload.disagreement === 'boolean' ? <div className="pp-irow"><span className="pp-ikey">分歧</span><span className={`pp-ival ${overviewPayload.disagreement ? 'text-sky-700' : 'text-ink-400'}`}>{overviewPayload.disagreement ? '有实质分歧' : '无分歧'}</span></div> : null}
                    </>
                  ) : null}
                </div>
              ) : null}
            </div>

            {/* ── 当前链路摘要 ── */}
            <div className="px-3 py-2.5">
              <div className="pp-section-header mb-2">当前链路摘要</div>
              <div className="space-y-0.5">
                {chainSummary.map((item) => (
                  <div key={item.label} className={`flex items-center gap-2 text-[11px] ${item.active ? 'font-medium text-ink-800' : item.done ? 'text-ink-500' : 'text-ink-300'}`}>
                    <span className={`shrink-0 w-3 text-center ${item.done ? 'text-emerald-600' : item.active ? 'text-[var(--pp-accent)]' : 'text-ink-200'}`}>
                      {item.done ? '✓' : item.active ? '▶' : '—'}
                    </span>
                    <span>{item.label}</span>
                  </div>
                ))}
              </div>
            </div>
          </>
        ) : null}

        {selectedTab === 'constraints' ? (
          <div className="divide-y divide-[var(--pp-border)]">

            {/* 当前生效概览 */}
            <div className="px-3 py-2.5">
              <div className="pp-section-header mb-1.5">当前生效概览</div>
              {activeMemories.length > 0 ? (
                <div className="text-[12px] leading-[1.5] text-ink-700">
                  本次生成受 <span className="font-semibold">{activeMemories.length}</span> 条约束影响
                </div>
              ) : (
                <div className="text-[12px] text-ink-400">当前没有生效约束</div>
              )}
              {impactTags.length > 0 ? (
                <div className="mt-1 text-[11px] text-ink-300">{impactTags.join(' · ')}</div>
              ) : null}
            </div>

            {/* 生效中的约束 */}
            {activeMemories.length > 0 ? (
              <div className="px-3 py-2.5">
                <div className="pp-section-header mb-1.5" data-testid="memory-influence-header">生效中的约束</div>
                <div className="divide-y divide-[var(--pp-border)]">
                  {activeMemories.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      data-testid={`context-memory-item-${item.id}`}
                      onClick={() => onMemorySelect(item.id)}
                      className="w-full py-1.5 text-left transition hover:bg-[var(--pp-surface-3)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--pp-accent-border)] rounded px-1"
                    >
                      <div className="flex items-baseline gap-1.5 min-w-0">
                        {item.pinned ? <span className="shrink-0 text-[9px] text-ink-300">◆</span> : null}
                        <span className="flex-1 min-w-0 truncate text-[12px] text-ink-700">{item.title}</span>
                        <span className="shrink-0 text-[10px] text-ink-300">{CATEGORY_LABEL[item.category] ?? item.category}</span>
                      </div>
                      {item.summary ? (
                        <div className="mt-0.5 text-[11px] leading-[1.4] text-ink-300 line-clamp-1 pl-3">{item.summary}</div>
                      ) : null}
                    </button>
                  ))}
                </div>
              </div>
            ) : null}

            {omittedMemories.length > 0 ? (
              <div className="px-3 py-2.5">
                <div className="pp-section-header mb-1.5">未纳入本次生成</div>
                <div className="space-y-1.5">
                  {omittedMemories.map((item) => (
                    <div key={item.id} className="text-[11px] leading-[1.4] text-ink-400">
                      <span className="text-ink-600">{item.title}</span>
                      <span className="ml-1">({item.reason})</span>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}

            {/* 影响说明 */}
            <div className="px-3 py-2.5">
              <div className="pp-section-header mb-1.5">影响说明</div>
              {selectedMemorySourceSummary ? (
                <div className="text-[11px] leading-[1.5] text-ink-500 mb-1.5">{selectedMemorySourceSummary}</div>
              ) : (
                <div className="text-[11px] leading-[1.5] text-ink-300 mb-1.5">
                  知识库中标记为「生效」的条目会在生成时自动注入当前链路，作为隐式约束影响输出结果。
                </div>
              )}
              {memoryStatusNotice ? (
                <div
                  data-testid="history-memory-status-notice"
                  className="mb-1.5 text-[11px] leading-5 text-[var(--pp-warning)]"
                >
                  {memoryStatusNotice}
                </div>
              ) : null}
              <button
                type="button"
                onClick={onOpenMemory}
                className="text-[11px] text-ink-400 hover:text-ink-700 transition-colors"
              >
                管理约束 →
              </button>
            </div>

          </div>
        ) : null}

        {selectedTab === 'trace' ? (
          <div className="px-3 py-2.5" data-testid="context-rail-trace-panel">
            {apData ? (
              <div className="space-y-3">
                {apData.verification.passed && (apData.trace.selected_mode === 'standard' || apData.trace.selected_mode === 'parliament') ? (
                  <span className="sr-only">验证通过</span>
                ) : null}

                {/* ── 决策结论 ── */}
                <div>
                  <div className="pp-section-header mb-1.5">决策结论</div>
                  {apData.final_answer ? (
                    <div className="text-[12px] leading-[1.5] text-ink-700 mb-1.5">{apData.final_answer}</div>
                  ) : null}
                  <div className="pp-irow">
                    <span className="pp-ikey">轮次</span>
                    <span className="pp-ival">{apData.trace.debate_rounds}</span>
                  </div>
                  {apData.trace.downgrade_reason ? (
                    <div className="pp-irow">
                      <span className="pp-ikey">降级</span>
                      <span className="pp-ival text-[var(--pp-warning)]" data-testid="ap-downgrade-reason">{apData.trace.downgrade_reason}</span>
                    </div>
                  ) : null}
                  {apData.trace.convergence_reason ? (
                    <div className="pp-irow">
                      <span className="pp-ikey">收敛</span>
                      <span className="pp-ival text-ink-400" data-testid="ap-convergence-reason">{apData.trace.convergence_reason}</span>
                    </div>
                  ) : null}
                </div>

                {/* ── 角色观点 ── */}
                {apData.debate_trace ? (
                  <div data-testid="ap-debate-trace-section">
                    <div className="pp-section-header mb-1.5">角色观点</div>
                    <div className="rounded border border-[var(--pp-border)] overflow-hidden">
                      {apData.debate_trace.judge ? (
                        <div className="pp-trace-role bg-[var(--pp-accent-soft)]/40">
                          <div className="pp-trace-role-name text-[var(--pp-accent)]">裁决者</div>
                          <div className="text-[10px] text-ink-300 leading-[1.3]">{AP_ROLE_META.judge.focus}</div>
                          <div className="text-[10px] text-ink-300 leading-[1.3]">{AP_ROLE_META.judge.responsibility}</div>
                          <details className="mt-0.5">
                            <summary className="cursor-pointer text-[10px] text-ink-300 hover:text-ink-400 select-none [&::-webkit-details-marker]:hidden list-none">否决边界 ›</summary>
                            <div className="mt-0.5 text-[10px] text-ink-300 leading-[1.3]">{AP_ROLE_META.judge.redLine}</div>
                          </details>
                          {apData.debate_trace.judge.judge_reasoning ? (
                            <div className="text-[11px] text-ink-600 leading-[1.4]">{apData.debate_trace.judge.judge_reasoning}</div>
                          ) : null}
                          {(apData.debate_trace.judge.key_evidence?.length ?? 0) > 0 ? (
                            <div className="mt-1 flex flex-wrap gap-1" data-testid="ap-key-evidence-chips">
                              {(apData.debate_trace.judge.key_evidence ?? []).map((eid) => (
                                <span key={eid} className="rounded px-1 text-[10px] font-mono text-ink-400 bg-[var(--pp-surface-3)]">{eid}</span>
                              ))}
                            </div>
                          ) : null}
                          {(apData.debate_trace.judge.rejected_alternatives?.length ?? 0) > 0 ? (
                            <div className="mt-0.5 text-[11px] text-ink-400">否决：{(apData.debate_trace.judge.rejected_alternatives ?? []).join('；')}</div>
                          ) : null}
                        </div>
                      ) : null}
                      {apData.debate_trace.planner ? (
                        <div className="pp-trace-role">
                          <div className="pp-trace-role-name">方案规划者</div>
                          <div className="text-[10px] text-ink-300 leading-[1.3]">{AP_ROLE_META.planner.focus}</div>
                          <div className="text-[10px] text-ink-300 leading-[1.3]">{AP_ROLE_META.planner.responsibility}</div>
                          <details className="mt-0.5">
                            <summary className="cursor-pointer text-[10px] text-ink-300 hover:text-ink-400 select-none [&::-webkit-details-marker]:hidden list-none">否决边界 ›</summary>
                            <div className="mt-0.5 text-[10px] text-ink-300 leading-[1.3]">{AP_ROLE_META.planner.redLine}</div>
                          </details>
                          {apData.debate_trace.planner.problem_statement ? (
                            <div className="text-[11px] text-ink-600 leading-[1.4] mb-0.5">{apData.debate_trace.planner.problem_statement}</div>
                          ) : null}
                          {(apData.debate_trace.planner.key_dimensions?.length ?? 0) > 0 ? (
                            <div className="text-[11px] text-ink-400">{(apData.debate_trace.planner.key_dimensions ?? []).join(' · ')}</div>
                          ) : null}
                        </div>
                      ) : null}
                      {apData.debate_trace.solver_conservative ? (
                        <div className="pp-trace-role">
                          <div className="pp-trace-role-name">方案主张者 · 保守</div>
                          <div className="text-[10px] text-ink-300 leading-[1.3]">{AP_ROLE_META.solver_conservative.focus}</div>
                          <div className="text-[10px] text-ink-300 leading-[1.3]">{AP_ROLE_META.solver_conservative.responsibility}</div>
                          <details className="mt-0.5">
                            <summary className="cursor-pointer text-[10px] text-ink-300 hover:text-ink-400 select-none [&::-webkit-details-marker]:hidden list-none">否决边界 ›</summary>
                            <div className="mt-0.5 text-[10px] text-ink-300 leading-[1.3]">{AP_ROLE_META.solver_conservative.redLine}</div>
                          </details>
                          <div className="text-[11px] font-medium text-ink-700 leading-[1.4]">{apData.debate_trace.solver_conservative.summary}</div>
                          {apData.debate_trace.solver_conservative.proposal ? (
                            <div className="mt-0.5 text-[11px] text-ink-400 leading-[1.4]">{apData.debate_trace.solver_conservative.proposal}</div>
                          ) : null}
                        </div>
                      ) : null}
                      {apData.debate_trace.solver_ambitious ? (
                        <div className="pp-trace-role">
                          <div className="pp-trace-role-name">方案主张者 · 进取</div>
                          <div className="text-[10px] text-ink-300 leading-[1.3]">{AP_ROLE_META.solver_ambitious.focus}</div>
                          <div className="text-[10px] text-ink-300 leading-[1.3]">{AP_ROLE_META.solver_ambitious.responsibility}</div>
                          <details className="mt-0.5">
                            <summary className="cursor-pointer text-[10px] text-ink-300 hover:text-ink-400 select-none [&::-webkit-details-marker]:hidden list-none">否决边界 ›</summary>
                            <div className="mt-0.5 text-[10px] text-ink-300 leading-[1.3]">{AP_ROLE_META.solver_ambitious.redLine}</div>
                          </details>
                          <div className="text-[11px] font-medium text-ink-700 leading-[1.4]">{apData.debate_trace.solver_ambitious.summary}</div>
                          {apData.debate_trace.solver_ambitious.proposal ? (
                            <div className="mt-0.5 text-[11px] text-ink-400 leading-[1.4]">{apData.debate_trace.solver_ambitious.proposal}</div>
                          ) : null}
                        </div>
                      ) : null}
                    </div>
                  </div>
                ) : null}

                {/* ── 分歧与风险 ── */}
                <div>
                  <div className="pp-section-header mb-1.5">分歧与风险</div>
                  {apData.debate_trace?.critic ? (
                    <div className="pp-trace-role" data-testid="ap-critic-diagnostics">
                      {didAgentParliamentRoleRun(apData.trace, 'critic') ? (
                        <>
                          <div className="flex flex-wrap gap-x-3 gap-y-0.5 mb-1">
                            {typeof apData.debate_trace.critic.substantive_disagreement === 'boolean' ? (
                              <span className={`text-[11px] ${agentParliamentDisagreementTone(apData.debate_trace.critic.substantive_disagreement)}`}>
                                {agentParliamentDisagreementLabel(apData.debate_trace.critic.substantive_disagreement)}
                              </span>
                            ) : null}
                            {apData.debate_trace.critic.sycophancy_flag ? (
                              <span className={`text-[11px] ${agentParliamentSycophancyTone(apData.debate_trace.critic.sycophancy_flag)}`}>
                                {agentParliamentSycophancyLabel(apData.debate_trace.critic.sycophancy_flag)}
                              </span>
                            ) : null}
                            {apData.debate_trace.critic.sycophancy_reason ? (
                              <span className="w-full text-[11px] text-ink-400">{apData.debate_trace.critic.sycophancy_reason}</span>
                            ) : null}
                          </div>
                          {(apData.debate_trace.critic.shared_blind_spots?.length ?? 0) > 0 ? (
                            <div className="text-[11px] text-ink-500 leading-[1.4]">盲点：{(apData.debate_trace.critic.shared_blind_spots ?? []).join('；')}</div>
                          ) : null}
                          {(apData.debate_trace.critic.preferred_elements?.length ?? 0) > 0 ? (
                            <div className="text-[11px] text-ink-500 leading-[1.4]">保留：{(apData.debate_trace.critic.preferred_elements ?? []).join('；')}</div>
                          ) : null}
                        </>
                      ) : (
                        <div data-testid="ap-critic-not-run" className="text-[11px] text-ink-300">未参与本次执行</div>
                      )}
                    </div>
                  ) : (
                    <div className="text-[11px] text-ink-300">当前无显著分歧</div>
                  )}
                  {apData.debate_trace?.verifier ? (
                    <div className="pp-trace-role mt-1">
                      <div className="pp-trace-role-name text-[10px]">验证结果</div>
                      {didAgentParliamentRoleRun(apData.trace, 'verifier') ? (
                        <>
                          <div className={`text-[11px] font-medium ${apData.debate_trace.verifier.passed ? 'text-ink-700' : 'text-[var(--pp-warning)]'}`}>
                            {apData.debate_trace.verifier.passed ? '验证通过' : '有待改进'}
                          </div>
                          {(apData.debate_trace.verifier.issues?.length ?? 0) > 0 ? (
                            <div className="mt-0.5 text-[11px] text-ink-400">问题：{(apData.debate_trace.verifier.issues ?? []).join('；')}</div>
                          ) : null}
                          {(apData.debate_trace.verifier.missing_constraints?.length ?? 0) > 0 ? (
                            <div className="mt-0.5 text-[11px] text-red-500">缺失约束：{(apData.debate_trace.verifier.missing_constraints ?? []).join('；')}</div>
                          ) : null}
                          {(apData.debate_trace.verifier.citation_gaps?.length ?? 0) > 0 ? (
                            <div className="mt-0.5 text-[11px] text-ink-400" data-testid="ap-citation-gaps">证据缺口：{(apData.debate_trace.verifier.citation_gaps ?? []).join('；')}</div>
                          ) : null}
                        </>
                      ) : (
                        <div data-testid="ap-verifier-not-run" className="text-[11px] text-ink-300">未参与本次执行</div>
                      )}
                    </div>
                  ) : null}
                </div>

                {/* ── 过程细节 (折叠) ── */}
                <details data-testid="ap-execution-info">
                  <summary className="cursor-pointer select-none py-1 text-[11px] font-medium text-ink-400 hover:text-ink-600 [&::-webkit-details-marker]:hidden">
                    过程细节
                  </summary>
                  <div className="mt-1 space-y-1.5">
                    {(apData.debate_trace?.rounds?.length ?? 0) > 1 ? (
                      <div className="rounded border border-[var(--pp-border)] overflow-hidden">
                        <div className="px-2.5 py-1.5 text-[10px] font-semibold uppercase tracking-[0.1em] text-ink-400">多轮修订 ({apData.debate_trace!.rounds!.length} 轮)</div>
                        {(apData.debate_trace!.rounds ?? []).map((round) => (
                          <div key={round.round_number} className="pp-trace-round px-2.5">
                            <div className="text-[10px] font-semibold uppercase tracking-[0.1em] text-ink-400 mb-1">Round {round.round_number}</div>
                            {round.solver_conservative?.summary ? (
                              <div className="pp-irow"><span className="pp-ikey" style={{width:'3rem'}}>保守</span><span className="pp-ival">{round.solver_conservative.summary}</span></div>
                            ) : null}
                            {round.solver_ambitious?.summary ? (
                              <div className="pp-irow"><span className="pp-ikey" style={{width:'3rem'}}>激进</span><span className="pp-ival">{round.solver_ambitious.summary}</span></div>
                            ) : null}
                            {(typeof round.critic?.substantive_disagreement === 'boolean' || round.critic?.sycophancy_flag) ? (
                              <div data-testid={`ap-round-critic-r${round.round_number}`} className="mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5">
                                {typeof round.critic?.substantive_disagreement === 'boolean' ? (
                                  <span className={`text-[11px] ${agentParliamentDisagreementTone(round.critic.substantive_disagreement)}`}>{agentParliamentDisagreementLabel(round.critic.substantive_disagreement)}</span>
                                ) : null}
                                {round.critic?.sycophancy_flag ? (
                                  <span className={`text-[11px] ${agentParliamentSycophancyTone(round.critic.sycophancy_flag)}`}>{agentParliamentSycophancyLabel(round.critic.sycophancy_flag)}</span>
                                ) : null}
                              </div>
                            ) : null}
                            {round.stance_shift_conservative ? (
                              <div data-testid={`ap-stance-shift-conservative-r${round.round_number}`} className="pp-irow mt-0.5">
                                <span className={`pp-ikey ${agentParliamentShiftLevelTone(round.stance_shift_conservative.change_level)}`} style={{width:'3rem'}}>保守↻</span>
                                <span className="pp-ival">
                                  <span className={`${agentParliamentShiftLevelTone(round.stance_shift_conservative.change_level)} mr-1`}>{agentParliamentShiftLevelLabel(round.stance_shift_conservative.change_level)}</span>
                                  {round.stance_shift_conservative.summary}
                                  {round.stance_shift_conservative.confidence_delta !== 0 ? (
                                    <span className="text-ink-300 ml-1">Δ{formatConfidenceDelta(round.stance_shift_conservative.confidence_delta)}</span>
                                  ) : null}
                                </span>
                              </div>
                            ) : null}
                            {round.stance_shift_ambitious ? (
                              <div data-testid={`ap-stance-shift-ambitious-r${round.round_number}`} className="pp-irow mt-0.5">
                                <span className={`pp-ikey ${agentParliamentShiftLevelTone(round.stance_shift_ambitious.change_level)}`} style={{width:'3rem'}}>激进↻</span>
                                <span className="pp-ival">
                                  <span className={`${agentParliamentShiftLevelTone(round.stance_shift_ambitious.change_level)} mr-1`}>{agentParliamentShiftLevelLabel(round.stance_shift_ambitious.change_level)}</span>
                                  {round.stance_shift_ambitious.summary}
                                  {round.stance_shift_ambitious.confidence_delta !== 0 ? (
                                    <span className="text-ink-300 ml-1">Δ{formatConfidenceDelta(round.stance_shift_ambitious.confidence_delta)}</span>
                                  ) : null}
                                </span>
                              </div>
                            ) : null}
                          </div>
                        ))}
                      </div>
                    ) : null}
                    <div className="rounded border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-3 py-2 pp-mono space-y-0.5 text-[10px]">
                      {apData.result_status ? (
                        <div data-testid="ap-result-status" className={apData.result_status === 'needs_review' ? 'text-[var(--pp-warning)]' : 'text-ink-400'}>
                          status: {apData.result_status}
                        </div>
                      ) : null}
                      {apData.trace.role_preset ? (
                        <div data-testid="ap-role-preset" className="text-ink-400">preset: {apData.trace.role_preset}</div>
                      ) : null}
                      {apData.trace.transcript_path ? (
                        <div data-testid="ap-transcript-path" className="break-all text-ink-400">transcript: {apData.trace.transcript_path}</div>
                      ) : null}
                      {Object.keys(apData.trace.role_max_tokens ?? {}).length > 0 ? (
                        <div data-testid="ap-role-max-tokens" className="text-ink-400">
                          max_tokens: {Object.entries(apData.trace.role_max_tokens ?? {}).map(([role, limit]) => `${agentParliamentRoleLabel(role)}=${limit}`).join(' · ')}
                        </div>
                      ) : null}
                      <div>rounds: {apData.trace.debate_rounds} · latency: {apData.trace.latency_ms}ms</div>
                      {apData.trace.selected_mode ? (
                        <div data-testid="ap-selected-mode" className="text-ink-400">策略: {apData.trace.requested_mode} → {apData.trace.selected_mode}</div>
                      ) : null}
                      {apData.trace.route_reason ? (
                        <div data-testid="ap-route-reason" className="text-ink-400">原因: {apData.trace.route_reason}</div>
                      ) : null}
                      {agentParliamentUsageHasValue(apData.trace.usage_total as AgentParliamentUsage | undefined) ? (
                        <div className="pp-ival pp-mono" data-testid="ap-usage-total">{formatAgentParliamentUsage(apData.trace.usage_total as AgentParliamentUsage)}</div>
                      ) : null}
                      {Object.keys(apData.trace.per_role_usage ?? {}).length > 0 ? (
                        <div className="mt-1">
                          <div className="text-ink-400 mb-0.5">角色 token：</div>
                          {Object.entries(apData.trace.per_role_usage ?? {}).map(([role, usage]) => (
                            <div key={role} data-testid={`ap-usage-${role}`} className="text-ink-500">
                              {agentParliamentRoleLabel(role)} · {formatAgentParliamentUsage(usage as AgentParliamentUsage)}
                            </div>
                          ))}
                        </div>
                      ) : null}
                    </div>
                    {apData.parliament_markdown ? (
                      <details>
                        <summary className="cursor-pointer select-none py-1 text-[11px] font-medium text-ink-400 hover:text-ink-600 [&::-webkit-details-marker]:hidden">
                          完整裁决报告
                        </summary>
                        <div className="mt-1 rounded border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-3 py-2">
                          <pre className="overflow-x-auto whitespace-pre-wrap text-[10px] leading-5 text-ink-400 pp-scrollbar">{apData.parliament_markdown}</pre>
                        </div>
                      </details>
                    ) : null}
                  </div>
                </details>

              </div>
            ) : councilData ? (
              <div className="space-y-3">

                {/* ── 决策结论 ── */}
                <div>
                  <div className="pp-section-header mb-1.5">决策结论</div>
                  {councilData.judge.conclusion ? (
                    <div className="text-[12px] leading-[1.5] text-ink-700 mb-1.5">{councilData.judge.conclusion}</div>
                  ) : null}
                  {councilData.judge.next_action ? (
                    <div className="text-[11px] text-ink-500">{councilData.judge.next_action}</div>
                  ) : null}
                  {(councilData.judge.next_steps?.length ?? 0) > 0 ? (
                    <div className="mt-1.5 space-y-0.5">
                      {councilData.judge.next_steps.map((step, i) => (
                        <div key={i} className="flex gap-1.5 text-[11px] text-ink-500">
                          <span className="shrink-0 text-ink-300">{i + 1}.</span>
                          <span>{step}</span>
                        </div>
                      ))}
                    </div>
                  ) : null}
                </div>

                {/* ── 角色观点 ── */}
                <div>
                  <div className="pp-section-header mb-1.5">角色观点</div>
                  <div className="rounded border border-[var(--pp-border)] overflow-hidden">
                    {(['product_owner', 'user_advocate', 'architect', 'task_planner'] as const).map((key) => {
                      const meta = COUNCIL_ROLE_META[key]
                      const data = councilData[key]
                      return (
                      <div key={key} className="pp-trace-role">
                        <div className="pp-trace-role-name">{meta?.displayName ?? key}</div>
                        {meta?.focus ? <div className="text-[10px] text-ink-300 leading-[1.3]">{meta.focus}</div> : null}
                        {meta?.responsibility ? <div className="text-[10px] text-ink-300 leading-[1.3]">{meta.responsibility}</div> : null}
                        {meta?.redLine ? (
                          <details className="mt-0.5">
                            <summary className="cursor-pointer text-[10px] text-ink-300 hover:text-ink-400 select-none [&::-webkit-details-marker]:hidden list-none">否决边界 ›</summary>
                            <div className="mt-0.5 text-[10px] text-ink-300 leading-[1.3]">{meta.redLine}</div>
                          </details>
                        ) : null}
                        {data.summary ? (
                          <div className="text-[11px] text-ink-700 leading-[1.4]">{data.summary}</div>
                        ) : null}
                        {data.recommendation ? (
                          <div className="mt-0.5 text-[11px] text-ink-500 leading-[1.4]">{data.recommendation}</div>
                        ) : null}
                        {(data.risks?.length ?? 0) > 0 ? (
                          <div className="mt-0.5 text-[11px] text-[var(--pp-warning)]">风险：{data.risks.join('；')}</div>
                        ) : null}
                      </div>
                      )
                    })}
                  </div>
                </div>

                {/* ── 分歧与风险 ── */}
                <div>
                  <div className="pp-section-header mb-1.5">分歧与风险</div>
                  {(councilData.judge.disagreements?.length ?? 0) > 0 ? (
                    <div className="mb-1.5 space-y-0.5">
                      {councilData.judge.disagreements.map((d, i) => (
                        <div key={i} className="text-[11px] text-sky-700 leading-[1.4]">· {d}</div>
                      ))}
                    </div>
                  ) : (
                    <div className="text-[11px] text-ink-300 mb-1.5">当前无显著分歧</div>
                  )}
                  {(councilData.judge.risks?.length ?? 0) > 0 ? (
                    <div className="space-y-0.5">
                      {councilData.judge.risks.map((r, i) => (
                        <div key={i} className="text-[11px] text-[var(--pp-warning)] leading-[1.4]">· {r}</div>
                      ))}
                    </div>
                  ) : null}
                  {(councilData.judge.needs_more_information?.length ?? 0) > 0 ? (
                    <div className="mt-1.5 space-y-0.5">
                      <div className="text-[10px] font-medium text-ink-400 uppercase tracking-[0.1em]">待补充</div>
                      {councilData.judge.needs_more_information.map((item, i) => (
                        <div key={i} className="text-[11px] text-ink-400 leading-[1.4]">· {item}</div>
                      ))}
                    </div>
                  ) : null}
                </div>

                {/* ── 过程细节 (折叠) ── */}
                <details>
                  <summary className="cursor-pointer select-none py-1 text-[11px] font-medium text-ink-400 hover:text-ink-600 [&::-webkit-details-marker]:hidden">
                    过程细节
                  </summary>
                  <div className="mt-1 rounded border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-3 py-2 pp-mono text-[10px] space-y-0.5">
                    <div>mode: {councilData.trace.execution_mode}</div>
                    <div>roles: {councilData.trace.role_order.join(' → ')}</div>
                    <div className="text-ink-300">at: {councilData.trace.generated_at}</div>
                  </div>
                </details>

              </div>
            ) : (
              <div className="space-y-1.5">
                <div className="text-[12px] text-ink-600">当前还没有多人决策结果</div>
                <div className="text-[11px] leading-[1.5] text-ink-400">在 PRD、技术方案或任务拆解中触发多人决策后，这里会显示结论、角色观点和分歧摘要。</div>
              </div>
            )}
          </div>
        ) : null}

        {selectedTab === 'history' ? (
          <div className="divide-y divide-[var(--pp-border)]">

            {/* 最近可回填记录 */}
            <div className="px-3 py-2.5">
              <div className="pp-section-header mb-1.5">最近可回填记录</div>
              {recentHistory.length === 0 ? (
                <div className="text-[12px] text-ink-300">暂无记录</div>
              ) : (
                <div className="divide-y divide-[var(--pp-border)]">
                  {recentHistory.map((item) => (
                    <div key={item.id} data-testid={`history-record-${item.id}`} className="group py-1.5">
                      <div className="flex items-start gap-2">
                        <div className="min-w-0 flex-1">
                          <div className="truncate text-[12px] font-medium text-ink-700 leading-[1.4]">{item.title}</div>
                          <div className="flex items-center gap-1.5 mt-0.5 flex-wrap">
                            <span className="text-[10px] text-ink-400 font-medium">{item.typeLabel}</span>
                            <span className="text-[10px] text-ink-300 pp-mono">{item.updatedAt}</span>
                            {item.memoryStatus ? (
                              <span data-testid={`history-memory-status-${item.id}`} className="text-[10px] text-ink-300">
                                {item.memoryStatus}
                              </span>
                            ) : null}
                            {item.memoryRelation ? (
                              <span data-testid={`history-memory-relation-${item.id}`} className="text-[10px] text-ink-300">
                                {item.memoryRelation}
                              </span>
                            ) : null}
                          </div>
                          {item.summary ? (
                            <div className="mt-0.5 text-[11px] leading-[1.4] text-ink-400 line-clamp-1">{item.summary}</div>
                          ) : null}
                        </div>
                        <div className="flex shrink-0 items-center gap-0.5 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100">
                          <button
                            type="button"
                            onClick={() => onHistorySelect(item.id)}
                            className="rounded px-1.5 py-0.5 text-[11px] text-ink-400 hover:text-ink-700 hover:bg-[var(--pp-surface-3)] transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--pp-accent-border)]"
                          >
                            回填
                          </button>
                          <button
                            type="button"
                            onClick={() => onHistoryAppend(item.id)}
                            className="rounded px-1.5 py-0.5 text-[11px] text-ink-400 hover:text-ink-700 hover:bg-[var(--pp-surface-3)] transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--pp-accent-border)]"
                          >
                            追加
                          </button>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* 如何带回链路 */}
            <div className="px-3 py-2.5">
              <div className="pp-section-header mb-1.5">如何带回链路</div>
              <div className="text-[11px] leading-[1.5] text-ink-300">
                选择记录后可将内容回填到当前链路继续生成，或追加到知识库作为长期约束。
              </div>
            </div>

            {/* 快捷动作 */}
            <div className="px-3 py-2">
              <button
                type="button"
                onClick={onOpenHistory}
                className="text-[11px] text-ink-400 hover:text-ink-600 transition-colors"
              >
                查看全部历史 →
              </button>
            </div>

          </div>
        ) : null}
      </div>
    </div>
  )
}
