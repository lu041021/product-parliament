import type { AgentParliamentData } from '../types'
import { useEffect, useRef, useState } from 'react'
import { apRoleDisplayName } from '../roleMetadata'

export type ApStreamProgressEntry = {
  role: string
  roundNumber: number
  payload: Record<string, unknown>
}

const BRIEF_ROLE_KEYS = ['planner', 'solver_conservative', 'solver_ambitious', 'critic'] as const
type BriefRoleKey = typeof BRIEF_ROLE_KEYS[number]

const BRIEF_ROLE_META: Record<BriefRoleKey, { title: string; focus: string }> = {
  planner: { title: '产品负责人', focus: '明确真正要解决的问题，判断目标和范围。' },
  solver_conservative: { title: '用户代表', focus: '站在目标用户角度检查场景、价值和使用成本。' },
  solver_ambitious: { title: '技术负责人', focus: '判断可实现性，识别技术约束和实现边界。' },
  critic: { title: '质疑者', focus: '找出歧义、遗漏、冲突和没有依据的过度设计。' },
}

function isBriefRole(role: string): role is BriefRoleKey {
  return (BRIEF_ROLE_KEYS as readonly string[]).includes(role)
}

export type AgentParliamentPanelProps = {
  apInputText: string
  apInputKind: 'idea' | 'prd' | 'tech_plan' | 'task'
  apMode: 'fast' | 'standard' | 'risk'
  apModels: string
  apContextualMemory: string
  onApInputTextChange: (value: string) => void
  onApInputKindChange: (value: 'idea' | 'prd' | 'tech_plan' | 'task') => void
  onApModeChange: (value: 'fast' | 'standard' | 'risk') => void
  onApModelsChange: (value: string) => void
  onApContextualMemoryChange: (value: string) => void
  apStreamProgress: ApStreamProgressEntry[]
  apCurrentStageLabel: string
  apData: AgentParliamentData | null
  apLoading: boolean
  apError: string
  apCopyMessage: string
  apRelayMessage: string
  apHistoryMessage: string
  onRegenerate: (contextOverride?: string) => void
  onCancel: () => void
  onCopyFinalAnswer: () => void
  onSaveHistory: () => void
  onSaveToMemory: () => void
  onContinueWithAssumptions: () => void
}

function ListSection({ title, items, emptyText = '暂无记录' }: { title: string; items?: string[]; emptyText?: string }) {
  const values = (items ?? []).filter(Boolean)
  return (
    <section className="border-t border-[var(--pp-border)] pt-3">
      <h3 className="text-xs font-semibold text-ink-700">{title}</h3>
      {values.length ? (
        <ul className="mt-2 space-y-1.5 text-sm leading-6 text-ink-700">
          {values.map((item, index) => <li key={`${item}-${index}`} className="pl-4 before:mr-2 before:text-ink-300 before:content-['•']">{item}</li>)}
        </ul>
      ) : <p className="mt-2 text-sm text-ink-400">{emptyText}</p>}
    </section>
  )
}

function roleSummary(role: string, payload: Record<string, unknown>): string {
  if (role === 'planner') return String(payload.problem_statement ?? payload.summary ?? '')
  if (role === 'critic') {
    const blindSpots = payload.shared_blind_spots
    return Array.isArray(blindSpots) ? String(blindSpots[0] ?? '') : String(payload.sycophancy_reason ?? '')
  }
  if (role === 'judge') return String(payload.final_answer ?? payload.judge_reasoning ?? '')
  return String(payload.summary ?? payload.proposal ?? '')
}

export function AgentParliamentPanel(props: AgentParliamentPanelProps) {
  const {
    apInputText, apInputKind, apMode, apModels, apContextualMemory, onApInputTextChange,
    onApInputKindChange, onApModeChange, onApModelsChange, onApContextualMemoryChange, apStreamProgress,
    apCurrentStageLabel, apData, apLoading, apCopyMessage, apRelayMessage, apHistoryMessage,
    onRegenerate, onCancel, onCopyFinalAnswer, onSaveHistory, onSaveToMemory, onContinueWithAssumptions,
  } = props
  const decisionStatus = apData?.decision_status ?? 'ready_for_codex'
  const questions = (apData?.clarifying_questions ?? apData?.needs_more_information ?? []).slice(0, 3)
  const codexPrompt = apData?.codex_prompt ?? ''
  const roles = apData?.positions ?? []
  const critic = apData?.debate_trace?.critic
  const planner = apData?.debate_trace?.planner
  const positionFor = (role: string) => roles.find((item) => item.role === role)
  const criticSummary = critic
    ? critic.shared_blind_spots?.[0]
      ?? critic.conservative_issues?.[0]
      ?? critic.ambitious_issues?.[0]
      ?? (critic.substantive_disagreement ? '角色之间存在需要取舍的实质分歧。' : '')
    : ''
  const roleViews = [
    {
      role: 'planner' as const,
      summary: [planner?.problem_statement, planner?.suggested_approach].filter(Boolean).join(' '),
      risks: [],
    },
    {
      role: 'solver_conservative' as const,
      summary: positionFor('solver_conservative')?.summary || positionFor('solver_conservative')?.proposal || '',
      risks: positionFor('solver_conservative')?.risks ?? [],
    },
    {
      role: 'solver_ambitious' as const,
      summary: positionFor('solver_ambitious')?.summary || positionFor('solver_ambitious')?.proposal || '',
      risks: positionFor('solver_ambitious')?.risks ?? [],
    },
    {
      role: 'critic' as const,
      summary: criticSummary,
      risks: [],
    },
  ]
  const visibleProgress = apStreamProgress.filter((entry) => isBriefRole(entry.role))
  const [promptConfirmed, setPromptConfirmed] = useState(false)
  const [clarificationDraft, setClarificationDraft] = useState('')
  const clarificationInputRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    setPromptConfirmed(false)
    setClarificationDraft('')
  }, [apData?.history_record_id])

  return (
    <div className="space-y-5">
      <section className="space-y-3">
        <label className="block">
          <span className="pp-field-label">你想做什么？</span>
          <textarea
            value={apInputText}
            onChange={(event) => onApInputTextChange(event.target.value)}
            placeholder="输入要评估的产品、技术或任务问题……"
            rows={5}
            className="mt-1 w-full resize-y rounded border border-[var(--pp-border)] bg-white px-4 py-3 text-sm leading-6 text-ink-800 placeholder-ink-300 focus:border-[var(--pp-accent-border)] focus:outline-none"
          />
        </label>
        <label className="flex items-center gap-2 text-xs text-ink-500">
          <span className="font-medium text-ink-700">需求类型</span>
          <select
            aria-label="需求类型"
            value={apInputKind}
            onChange={(event) => onApInputKindChange(event.target.value as AgentParliamentPanelProps['apInputKind'])}
            className="rounded border border-[var(--pp-border)] bg-white px-2.5 py-1.5 text-xs text-ink-700 focus:border-[var(--pp-accent-border)] focus:outline-none"
          >
            <option value="idea">模糊想法</option>
            <option value="prd">PRD</option>
            <option value="tech_plan">技术方案</option>
            <option value="task">任务</option>
          </select>
        </label>
        {!apData ? (
          <section data-testid="ap-role-roster" className="border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
            <div className="flex items-baseline justify-between gap-3">
              <h2 className="text-sm font-semibold text-ink-900">参与讨论的角色</h2>
              <span className="text-xs text-ink-400">自动分析 · 互相质疑 · 综合结论</span>
            </div>
            <div className="mt-3 grid gap-2 sm:grid-cols-2">
              {BRIEF_ROLE_KEYS.map((role) => (
                <article key={role} className="border border-[var(--pp-border)] bg-white px-3 py-2.5">
                  <h3 className="text-xs font-semibold text-ink-800">{BRIEF_ROLE_META[role].title}</h3>
                  <p className="mt-1 text-xs leading-5 text-ink-500">{BRIEF_ROLE_META[role].focus}</p>
                </article>
              ))}
            </div>
          </section>
        ) : null}
        <details className="border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-3 py-2">
          <summary className="cursor-pointer text-xs font-medium text-ink-600 hover:text-ink-800">更多设置</summary>
          <div className="mt-3 space-y-3">
            <div role="group" aria-label="决策模式">
              <span className="text-xs font-medium text-ink-700">决策模式</span>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {([['fast', '快速'], ['standard', '标准议会'], ['risk', '风险审查']] as const).map(([value, label]) => (
                  <button
                    className={`rounded border px-2.5 py-1.5 text-xs ${apMode === value ? 'border-[var(--pp-accent-border)] bg-[var(--pp-accent-soft)] text-[var(--pp-accent)]' : 'border-[var(--pp-border)] bg-white text-ink-500'}`}
                    key={value}
                    type="button"
                    aria-pressed={apMode === value}
                    onClick={() => onApModeChange(value)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
            <label className="block text-xs text-ink-700">
              <span className="font-medium">背景和约束</span>
              <textarea
                aria-label="背景和约束"
                placeholder="目标用户、已有技术、兼容性、时间或安全要求……"
                value={apContextualMemory}
                onChange={(event) => onApContextualMemoryChange(event.target.value)}
                rows={3}
                className="mt-1 w-full resize-y rounded border border-[var(--pp-border)] bg-white px-3 py-2 text-sm leading-6 text-ink-800 focus:border-[var(--pp-accent-border)] focus:outline-none"
              />
            </label>
            <details>
              <summary className="cursor-pointer text-xs font-medium text-ink-500 hover:text-ink-700">高级模式 — 手动编辑模型分配字符串</summary>
              <textarea
                aria-label="模型分配"
                placeholder={'普通：claude-opus-4-8\n角色：planner=gpt-4.1\n跨供应商：solver_ambitious=deepseek:deepseek-chat'}
                value={apModels}
                onChange={(event) => onApModelsChange(event.target.value)}
                rows={4}
                className="mt-2 w-full resize-y rounded border border-[var(--pp-border)] bg-white px-3 py-2 font-mono text-xs leading-5 text-ink-800 focus:border-[var(--pp-accent-border)] focus:outline-none"
              />
            </details>
          </div>
        </details>
      </section>

      {(apCurrentStageLabel || visibleProgress.length > 0) ? (
        <section className="border-y border-[var(--pp-border)] py-3" data-testid="ap-stream-progress">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold text-ink-700">辩论进度</h3>
            {apCurrentStageLabel ? <span data-testid="ap-current-stage" className="text-xs text-ink-400">{apCurrentStageLabel}</span> : null}
          </div>
          {visibleProgress.length ? (
            <div className="mt-2 grid gap-1.5 sm:grid-cols-2">
              {visibleProgress.map((entry, index) => (
                <div key={`${entry.role}-${entry.roundNumber}-${index}`} data-testid={`ap-progress-${entry.role}-r${entry.roundNumber}`} className="rounded border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-3 py-2 text-xs text-ink-600">
                  <span className="font-medium text-ink-800">{apRoleDisplayName(entry.role)}</span>
                  <span className="ml-1 text-ink-300">第 {entry.roundNumber} 轮</span>
                  {roleSummary(entry.role, entry.payload) ? <div className="mt-1 line-clamp-2">{roleSummary(entry.role, entry.payload)}</div> : null}
                </div>
              ))}
            </div>
          ) : null}
        </section>
      ) : null}

      {apRelayMessage ? <p className="text-sm text-ink-500" role="status">{apRelayMessage}</p> : null}

      {apData ? (
        <div className="space-y-5" data-testid="ap-codex-brief">
          <section className={`border px-4 py-4 ${decisionStatus === 'needs_clarification' ? 'border-amber-200 bg-amber-50/60' : 'border-emerald-200 bg-emerald-50/50'}`}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="text-xs font-semibold text-ink-600">当前状态</p>
                <p className="mt-1 text-base font-semibold text-ink-900">{decisionStatus === 'needs_clarification' ? '需要补充信息' : '可以交给 Codex'}</p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {decisionStatus === 'needs_clarification' ? (
                  <>
                    <button type="button" onClick={() => clarificationInputRef.current?.focus()} className="pp-btn-ghost text-xs">补充信息</button>
                    <button type="button" onClick={() => onRegenerate()} disabled={apLoading} className="pp-btn-ghost text-xs">重新辩论</button>
                    <button type="button" onClick={onContinueWithAssumptions} className="pp-btn-ghost text-xs">基于明确假设继续</button>
                  </>
                ) : null}
                <button type="button" onClick={onSaveHistory} className="pp-btn-ghost text-xs">保存历史</button>
              </div>
            </div>
            {apHistoryMessage ? <p className="mt-2 text-xs text-ink-500" role="status">{apHistoryMessage}</p> : null}
            {questions.length ? (
              <ol className="mt-3 space-y-1 text-sm leading-6 text-ink-700">
                {questions.map((question, index) => <li key={`${question}-${index}`}>{index + 1}. {question}</li>)}
              </ol>
            ) : null}
          </section>

          <section data-testid="ap-decision-summary" className="border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--pp-accent)]">最终结论</p>
                <p className="mt-2 text-sm leading-6 text-ink-800">{apData.final_answer}</p>
              </div>
              <div className="shrink-0 text-right text-xs text-ink-500">
                <div>评分 <span className="font-semibold text-ink-800">{apData.final_score.total}/50</span></div>
                <div className="mt-1">{apData.verification.passed ? '验证通过' : '验证未通过'}</div>
              </div>
            </div>
            {apData.conflicts.length ? (
              <ListSection
                title="关键分歧"
                items={apData.conflicts.map((conflict) => [conflict.point, ...conflict.positions].filter(Boolean).join('：'))}
              />
            ) : null}
            {apData.verification.issues.length ? <ListSection title="问题" items={apData.verification.issues} /> : null}
            {apData.verification.missing_constraints.length ? <ListSection title="缺失约束" items={apData.verification.missing_constraints} /> : null}
            {apData.verification.format_warnings.length ? <ListSection title="格式提醒" items={apData.verification.format_warnings} /> : null}
            {apData.next_steps.length ? <ListSection title="下一步" items={apData.next_steps} /> : null}
            {(apData.tradeoffs ?? apData.rejected_alternatives).length ? (
              <ListSection title="方案取舍" items={apData.tradeoffs ?? apData.rejected_alternatives} />
            ) : null}
          </section>

          <details data-testid="ap-evidence-summary" className="border border-[var(--pp-border)] bg-white px-4 py-3">
            <summary className="cursor-pointer text-sm font-medium text-ink-700">裁决依据</summary>
            <pre className="mt-3 max-h-72 overflow-y-auto whitespace-pre-wrap text-sm leading-6 text-ink-600 pp-scrollbar">
              {apData.evidence_summary || '无可用依据'}
            </pre>
          </details>

          {decisionStatus === 'needs_clarification' ? (
            <section data-testid="ap-clarification-form" className="space-y-3 border border-amber-200 bg-amber-50/40 p-4">
              <div>
                <h2 className="text-sm font-semibold text-ink-900">补充你的回答</h2>
                <p className="mt-1 text-xs leading-5 text-ink-600">只回答上面的问题即可，四个角色会沿着同一条需求继续辩论。</p>
              </div>
              <textarea
                ref={clarificationInputRef}
                value={clarificationDraft}
                onChange={(event) => setClarificationDraft(event.target.value)}
                placeholder="回答待补充问题……"
                rows={4}
                className="w-full resize-y rounded border border-amber-200 bg-white px-4 py-3 text-sm leading-6 text-ink-800 placeholder-ink-300 focus:border-amber-400 focus:outline-none"
              />
              <button
                type="button"
                onClick={() => {
                  const answer = clarificationDraft.trim()
                  if (!answer) return
                  setClarificationDraft('')
                  onRegenerate(answer)
                }}
                disabled={apLoading || !clarificationDraft.trim()}
                className="pp-btn-primary text-xs disabled:cursor-not-allowed disabled:opacity-50"
              >
                补充信息并继续辩论
              </button>
            </section>
          ) : null}

          {roleViews.length ? (
            <section data-testid="ap-role-viewpoints">
              <h2 className="text-sm font-semibold text-ink-900">角色观点</h2>
              <div className="mt-2 grid gap-2 md:grid-cols-2">
                {roleViews.map((role) => (
                  <article key={role.role} className="border border-[var(--pp-border)] bg-white p-3">
                    <div className="flex items-baseline justify-between gap-2">
                      <h3 className="text-xs font-semibold text-ink-800">{apRoleDisplayName(role.role)}</h3>
                      <span className="text-[11px] text-ink-400">{BRIEF_ROLE_META[role.role].focus}</span>
                    </div>
                    <p className="mt-1 text-sm leading-6 text-ink-700">{role.summary || '等待该角色发言'}</p>
                    {role.risks.length ? <p className="mt-2 text-xs leading-5 text-amber-700">风险：{role.risks.join('；')}</p> : null}
                  </article>
                ))}
              </div>
            </section>
          ) : null}

          {critic ? (
            <section className="border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
              <h2 className="text-sm font-semibold text-ink-900">关键分歧</h2>
              <p className="mt-2 text-sm text-ink-700">{critic.substantive_disagreement ? '角色之间存在需要取舍的实质分歧。' : '角色没有发现实质分歧。'}</p>
              <ListSection title="质疑者发现" items={critic.shared_blind_spots} />
              <ListSection title="方案取舍" items={apData.tradeoffs ?? apData.rejected_alternatives} />
            </section>
          ) : null}

          {decisionStatus === 'ready_for_codex' ? (
            <section className="space-y-3 border border-[var(--pp-accent-border)] bg-white p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--pp-accent)]">Codex Brief</p>
                  <h2 className="mt-1 text-lg font-semibold text-ink-900">可以直接交给 Codex 的需求说明</h2>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button type="button" onClick={() => onRegenerate()} disabled={apLoading} className="pp-btn-ghost text-xs">重新辩论</button>
                  <button type="button" onClick={onSaveToMemory} className="pp-btn-ghost text-xs">保存为长期约束</button>
                  <button type="button" onClick={() => setPromptConfirmed(true)} className="pp-btn-primary text-xs">
                    {promptConfirmed ? '已确认，提示词已生成' : '确认并生成 Codex 提示词'}
                  </button>
                </div>
              </div>
              <textarea readOnly value={apData.codex_brief ?? apData.parliament_markdown} className="min-h-[520px] w-full resize-y rounded border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-4 py-3 font-mono text-sm leading-6 text-ink-800 outline-none" />
            </section>
          ) : null}

          {decisionStatus === 'ready_for_codex' && promptConfirmed && codexPrompt ? (
            <section className="space-y-3 border-2 border-[var(--pp-accent)] bg-[var(--pp-accent-soft)] p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--pp-accent)]">最终提示词</p>
                  <h2 className="mt-1 text-lg font-semibold text-ink-900">给 Codex 的最终提示词</h2>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {apHistoryMessage ? <span className="text-xs text-ink-500" role="status">{apHistoryMessage}</span> : null}
                  <button type="button" onClick={onCopyFinalAnswer} className="pp-btn-primary text-xs">{apCopyMessage || '复制 Codex 提示词'}</button>
                </div>
              </div>
              <textarea readOnly value={codexPrompt} className="min-h-[260px] w-full resize-y rounded border border-[var(--pp-accent-border)] bg-white px-4 py-3 font-mono text-sm leading-6 text-ink-900 outline-none" />
            </section>
          ) : null}

          <ListSection title="验收标准" items={apData.acceptance_criteria} />
          <ListSection title="明确不做的事情" items={apData.non_goals} />
          <ListSection title="技术约束" items={apData.constraints} />
          <ListSection title="风险和假设" items={[...(apData.risks ?? []), ...(apData.open_questions ?? [])]} />
        </div>
      ) : null}
    </div>
  )
}
