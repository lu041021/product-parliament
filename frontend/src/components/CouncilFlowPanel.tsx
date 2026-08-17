import type { ReactNode } from 'react'
import { MarkdownOutput } from './MarkdownOutput'
import { COUNCIL_ROLE_META } from '../roleMetadata'
import type { CouncilFlowData, CouncilInputKind, CouncilRoleOpinion, CouncilTaskPlannerOpinion } from '../types'

export type CouncilFlowPanelProps = {
  councilInput: string
  councilSourceKind: CouncilInputKind
  councilMarkdown: string
  councilData: CouncilFlowData | null
  onBringToTaskPlanner: () => void
  onSaveToMemory: () => void
}

function councilInputKindLabel(kind: CouncilInputKind): string {
  switch (kind) {
    case 'idea': return '当前想法'
    case 'prd': return '当前 PRD'
    case 'tech_plan': return '当前技术方案'
    case 'task': return '当前任务'
  }
}

function renderArray(items: string[], emptyText: string) {
  if (!items.length) {
    return <p className="text-sm text-ink-500">{emptyText}</p>
  }
  return (
    <ul className="space-y-2">
      {items.map((item) => (
        <li key={item} className="rounded-lg border border-[var(--pp-accent-border)]/50 bg-[var(--pp-accent-soft)] px-3 py-2 text-sm text-ink-700">
          {item}
        </li>
      ))}
    </ul>
  )
}

function renderCouncilRoleCard(title: string, opinion: CouncilRoleOpinion, extra?: ReactNode) {
  const meta = Object.values(COUNCIL_ROLE_META).find(m => m.displayName === title)
  const hasSecondary = opinion.recommendation || (opinion.risks?.length ?? 0) > 0 || (opinion.missing_information?.length ?? 0) > 0 || extra || meta?.redLine
  return (
    <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
      <h4 className="text-sm font-semibold text-ink-900">{title}</h4>
      {meta?.focus ? <p className="text-[10px] text-ink-400 leading-[1.3]">{meta.focus}</p> : null}
      {meta?.responsibility ? <p className="text-[10px] text-ink-400 leading-[1.3]">{meta.responsibility}</p> : null}
      <p className="mt-2 text-sm leading-6 text-ink-700">{opinion.summary}</p>
      {hasSecondary ? (
        <details className="mt-2">
          <summary className="cursor-pointer text-xs text-ink-400 hover:text-ink-600 select-none">详细观点</summary>
          <div className="mt-2 space-y-2">
            {meta?.redLine ? (
              <div className="pb-1.5 border-b border-[var(--pp-border)]">
                <div className="mb-0.5 text-[10px] font-semibold uppercase tracking-[0.1em] text-ink-400">否决边界</div>
                <p className="text-xs text-ink-400">{meta.redLine}</p>
              </div>
            ) : null}
            {opinion.recommendation ? (
              <p className="text-xs leading-5 text-ink-500">建议：{opinion.recommendation}</p>
            ) : null}
            {(opinion.risks?.length ?? 0) > 0 ? (
              <div>
                <div className="mb-1 text-xs font-semibold uppercase tracking-[0.18em] text-ink-500">风险</div>
                {renderArray(opinion.risks, '暂无')}
              </div>
            ) : null}
            {(opinion.missing_information?.length ?? 0) > 0 ? (
              <div>
                <div className="mb-1 text-xs font-semibold uppercase tracking-[0.18em] text-ink-500">待补信息</div>
                {renderArray(opinion.missing_information, '暂无')}
              </div>
            ) : null}
            {extra ? <div>{extra}</div> : null}
          </div>
        </details>
      ) : null}
    </div>
  )
}

export function CouncilFlowPanel({
  councilInput,
  councilSourceKind,
  councilMarkdown,
  councilData,
  onBringToTaskPlanner,
  onSaveToMemory,
}: CouncilFlowPanelProps) {
  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4 text-xs leading-5 text-ink-500">
        当前输入类型：{councilInputKindLabel(councilSourceKind)}
      </div>
      <section>
        <h3 className="mb-2 text-sm font-medium text-ink-700">原始输入（只读）</h3>
        <pre className="max-h-56 overflow-y-auto whitespace-pre-wrap rounded-lg border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-4 py-3 text-sm leading-6 text-ink-700 pp-scrollbar">
          {councilInput || '历史记录未保存原始输入'}
        </pre>
      </section>
      <div className="space-y-3">
        {councilMarkdown ? (
          <MarkdownOutput value={councilMarkdown} />
        ) : null}
        {councilData ? (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={onBringToTaskPlanner} className="pp-relay">
                转成任务输入
              </button>
              <button type="button" onClick={onSaveToMemory} className="pp-relay">
                沉淀裁决到 Memory
              </button>
            </div>
            <div className="rounded-lg border border-[var(--pp-accent-border)] bg-[var(--pp-accent-soft)]/70 p-4">
              <h4 className="text-sm font-semibold text-ink-900">裁决者最终裁决</h4>
              <p className="text-[10px] text-ink-400 leading-[1.3]">{COUNCIL_ROLE_META.judge.focus}</p>
              <p className="text-[10px] text-ink-400 leading-[1.3]">{COUNCIL_ROLE_META.judge.responsibility}</p>
              <p className="mt-2 text-sm leading-6 text-ink-800">{councilData.judge.conclusion}</p>
              <p className="mt-2 text-xs leading-5 text-ink-600">采纳理由：{councilData.judge.adopted_rationale}</p>
              <div className="mt-3 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                <div>
                  <div className="mb-2 text-xs font-semibold uppercase tracking-[0.18em] text-ink-500">分歧点</div>
                  {renderArray(councilData.judge.disagreements, '暂无')}
                </div>
                <div>
                  <div className="mb-2 text-xs font-semibold uppercase tracking-[0.18em] text-ink-500">被否决方案</div>
                  {renderArray(councilData.judge.rejected_alternatives ?? [], '无备选')}
                </div>
                <div>
                  <div className="mb-2 text-xs font-semibold uppercase tracking-[0.18em] text-ink-500">风险</div>
                  {renderArray(councilData.judge.risks, '暂无')}
                </div>
                <div>
                  <div className="mb-2 text-xs font-semibold uppercase tracking-[0.18em] text-ink-500">下一步</div>
                  {renderArray(councilData.judge.next_steps, '暂无')}
                </div>
              </div>
              {(councilData.judge.needs_more_information?.length ?? 0) > 0 ? (
                <div className="mt-3 border-t border-[var(--pp-accent-border)]/40 pt-3">
                  <div className="mb-1.5 text-xs font-semibold uppercase tracking-[0.18em] text-ink-500">待补充信息</div>
                  {renderArray(councilData.judge.needs_more_information, '无')}
                </div>
              ) : null}
            </div>
            <div className="rounded-lg border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-3">
              <details>
                <summary className="cursor-pointer text-xs font-medium text-ink-400 hover:text-ink-600">角色详情（展开查看各角色原始观点）</summary>
                <div className="mt-3 space-y-3">
                  {renderCouncilRoleCard('产品负责人', councilData.product_owner)}
                  {renderCouncilRoleCard('用户代表', councilData.user_advocate)}
                  {renderCouncilRoleCard('技术负责人', councilData.architect)}
                  {renderCouncilRoleCard(
                    '交付负责人',
                    councilData.task_planner as CouncilTaskPlannerOpinion,
                    <div>
                      <div className="mb-2 text-xs font-semibold uppercase tracking-[0.18em] text-ink-500">MVP 任务</div>
                      {renderArray(councilData.task_planner.mvp_tasks, '暂无')}
                    </div>,
                  )}
                </div>
              </details>
            </div>
            <div className="rounded-lg border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-4 py-3 text-xs leading-6 text-ink-600">
              <details>
                <summary className="cursor-pointer font-semibold text-ink-400 hover:text-ink-600">议会 Trace</summary>
                <div className="mt-2 space-y-1">
                  <div>执行模式：{councilData.trace?.execution_mode || 'fixed_roles_single_model_sequential'}</div>
                  <div>角色顺序：{(councilData.trace?.role_order || ['product_owner', 'user_advocate', 'architect', 'task_planner', 'judge']).join(' -> ')}</div>
                  <div>生成时间：{councilData.trace?.generated_at || '未记录'}</div>
                </div>
              </details>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  )
}
