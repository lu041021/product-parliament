import { useEffect, useState, type ReactNode } from 'react'
import { MarkdownOutput } from './MarkdownOutput'
import type { Project } from '../types'
import type { NextAction, WorkspaceView } from '../utils/workspaceNav'

export function StreamOrMarkdown({ streamText, markdown }: { streamText: string; markdown: string }) {
  if (streamText) {
    return (
      <pre className="max-h-72 overflow-y-auto whitespace-pre-wrap rounded-[var(--pp-r-ctrl)] border border-[var(--pp-accent-border)] bg-[var(--pp-accent-soft)]/30 px-4 py-3 font-sans text-sm leading-6 text-ink-700 pp-scrollbar">
        {streamText}
      </pre>
    )
  }
  return <MarkdownOutput value={markdown} />
}



export type StageItem = { label: string; done: boolean; active: boolean }

export function ProjectHeader({
  projects,
  currentProjectId,
  onSelect,
  onCreate,
  creating,
  createName,
  onCreateNameChange,
  onCreateSubmit,
  onCreateCancel,
  onRepositoryPathSave,
}: {
  projects: Project[]
  currentProjectId: string | null
  onSelect: (id: string | null) => void
  onCreate: () => void
  creating: boolean
  createName: string
  onCreateNameChange: (v: string) => void
  onCreateSubmit: () => void
  onCreateCancel: () => void
  onRepositoryPathSave?: (path: string) => void
}) {
  const current = projects.find((p) => p.id === currentProjectId)
  const [repositoryPath, setRepositoryPath] = useState(current?.repository_path ?? '')

  useEffect(() => {
    setRepositoryPath(current?.repository_path ?? '')
  }, [current?.id, current?.repository_path])
  return (
    <div className="mb-3 flex flex-wrap items-center gap-2 text-ink-500">
      <span className="text-[10px] font-medium uppercase tracking-[0.16em] text-ink-300">Project</span>
      {projects.length > 0 ? (
        <select
          value={currentProjectId ?? ''}
          onChange={(e) => onSelect(e.target.value || null)}
          className="rounded-ctrl border border-[var(--pp-border)] bg-white px-2.5 py-1 text-xs font-medium text-ink-700 outline-none transition hover:border-[var(--pp-accent-border)] focus:border-[var(--pp-accent-border)]"
        >
          <option value="">全部记录</option>
          {projects.map((p) => (
            <option key={p.id} value={p.id}>{p.name}</option>
          ))}
        </select>
      ) : null}
      {current && onRepositoryPathSave ? (
        <span className="flex min-w-[280px] flex-1 items-center gap-1">
          <input
            value={repositoryPath}
            onChange={(e) => setRepositoryPath(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') onRepositoryPathSave(repositoryPath) }}
            placeholder="本地仓库路径（可选）"
            aria-label="本地仓库路径"
            className="min-w-0 flex-1 rounded-ctrl border border-[var(--pp-border)] bg-white px-2.5 py-1 text-xs text-ink-700 outline-none focus:border-[var(--pp-accent-border)]"
          />
          <button type="button" onClick={() => onRepositoryPathSave(repositoryPath)} className="pp-btn-ghost text-[11px] px-2.5 py-1">
            保存路径
          </button>
        </span>
      ) : null}
      {current ? (
        <span className={`rounded-pill px-2 py-0.5 text-[10px] font-medium ${
          current.status === 'active' ? 'bg-emerald-50 text-emerald-600' :
          current.status === 'paused' ? 'bg-[var(--pp-surface-3)] text-[var(--pp-warning)]' :
          'bg-[var(--pp-surface-3)] text-ink-400'
        }`}>{current.status === 'active' ? '进行中' : current.status === 'paused' ? '已暂停' : '已归档'}</span>
      ) : null}
      {creating ? (
        <span className="flex items-center gap-1">
          <input
            autoFocus
            value={createName}
            onChange={(e) => onCreateNameChange(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') onCreateSubmit(); if (e.key === 'Escape') onCreateCancel() }}
            placeholder="项目名称"
            className="rounded-ctrl border border-[var(--pp-border)] bg-white px-2.5 py-1 text-xs text-ink-800 outline-none focus:border-[var(--pp-accent-border)]"
          />
          <button type="button" onClick={onCreateSubmit} className="pp-btn-primary text-[11px] px-2.5 py-1">确认</button>
          <button type="button" onClick={onCreateCancel} className="pp-btn-ghost text-[11px] px-2.5 py-1">取消</button>
        </span>
      ) : (
        <button
          type="button"
          onClick={onCreate}
          className="pp-btn-ghost text-[11px] px-2.5 py-1"
        >
          + 新建项目
        </button>
      )}
    </div>
  )
}

export function StageRail({ stages }: { stages: StageItem[] }) {
  return (
    <div className="mb-2 flex items-center gap-0.5 overflow-x-auto no-scrollbar">
      {stages.map((s, i) => (
        <span key={i} className="flex shrink-0 items-center gap-0.5">
          <span className={`flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] transition-all ${
            s.done
              ? 'text-green-500/60'
              : s.active
              ? 'font-semibold text-[var(--pp-accent)]'
              : 'text-ink-200'
          }`}>
            <span aria-hidden="true" className="text-[9px]">{s.done ? '✓' : s.active ? '▸' : '·'}</span>
            <span>{s.label}</span>
          </span>
          {i < stages.length - 1 && <span className="text-[8px] text-ink-200/40">›</span>}
        </span>
      ))}
    </div>
  )
}

export type WorkbenchChainSectionProps = {
  step: string
  title: string
  description: string
  active: boolean
  done?: boolean
  helperText: string
  ctaLabel?: string
  onCta?: () => void
  activeNote?: string
  alwaysExpand?: boolean
  variant?: 'default' | 'terminal'
  children?: ReactNode
}

export function WorkbenchChainSection({
  step,
  title,
  description,
  active,
  done = false,
  helperText,
  ctaLabel,
  onCta,
  activeNote,
  alwaysExpand = false,
  variant = 'default',
  children,
}: WorkbenchChainSectionProps) {
  const isTerminal = variant === 'terminal'
  const expanded = active || alwaysExpand
  return (
    <section
      className={`rounded-xl border p-5 transition-colors md:p-6 ${
        active
          ? 'border-[var(--pp-border-strong)] bg-[var(--pp-surface-1)] shadow-[0_4px_16px_rgba(15,23,42,0.08),0_1px_3px_rgba(15,23,42,0.04)]'
          : done
            ? isTerminal
              ? 'border-[var(--pp-border-strong)] bg-[var(--pp-surface-2)]'
              : 'border-[var(--pp-border)] bg-[var(--pp-surface-1)]'
            : isTerminal
              ? 'border-[var(--pp-border)] bg-[var(--pp-surface-3)]'
              : 'border-[var(--pp-border)] bg-[var(--pp-surface-2)]'
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1.5">
          <div className={`text-[11px] font-semibold uppercase tracking-[0.22em] ${
            active ? 'text-[var(--pp-accent)]' : (done && !isTerminal) ? 'text-emerald-600' : 'text-ink-300'
          }`}>{step}</div>
          <div>
            <h2 className={
              active ? 'text-lg font-semibold text-ink-900'
              : done ? 'text-base font-medium text-ink-700'
              : expanded ? 'text-base font-medium text-ink-600'
              : 'text-base font-normal text-ink-400'
            }>{title}</h2>
            <p className={`mt-0.5 text-sm leading-6 ${
              active ? 'text-ink-600' : done ? 'text-ink-400' : expanded ? 'text-ink-500' : 'text-ink-300'
            }`}>{description}</p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {active ? (
            <span className="rounded-full bg-[var(--pp-accent-soft)] px-3 py-1 text-[11px] font-medium text-[var(--pp-accent)]">
              当前激活
            </span>
          ) : null}
          {done && !active ? (
            <span className="rounded-full bg-emerald-50 px-3 py-1 text-[11px] font-medium text-emerald-700">
              已有进展
            </span>
          ) : null}
        </div>
      </div>

      {active || alwaysExpand ? (
        <div className="mt-4 space-y-3">
          {activeNote ? (
            <div className="rounded-lg border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-3 py-2 text-[11px] leading-5 text-ink-400">
              {activeNote}
            </div>
          ) : null}
          {children}
        </div>
      ) : (
        <div className={`mt-4 rounded-xl px-4 py-3.5 ${
          done
            ? 'border border-[var(--pp-border)] bg-[var(--pp-surface-2)]'
            : 'border border-dashed border-[var(--pp-border)] bg-transparent'
        }`}>
          <p className={`text-sm leading-6 ${done ? 'text-ink-400' : 'text-ink-300'}`}>{helperText}</p>
          {ctaLabel && onCta ? (
            <button
              type="button"
              onClick={onCta}
              className="mt-3 rounded-full border border-[var(--pp-border)] bg-white px-3 py-1.5 text-xs font-medium text-ink-600 transition hover:border-[var(--pp-accent-border)] hover:text-[var(--pp-accent)]"
            >
              {ctaLabel}
            </button>
          ) : null}
        </div>
      )}
    </section>
  )
}

export function NextStepPanel({ action, onGo }: { action: NextAction; onGo: (view: WorkspaceView, stage?: string) => void }) {
  return (
    <div className="mb-2 flex items-center gap-2 border-b border-[var(--pp-border)] pb-2">
      <span className="shrink-0 text-[10px] font-medium uppercase tracking-[0.16em] text-ink-300">下一步</span>
      <span className="shrink-0 text-[12px] font-medium text-ink-600">{action.title}</span>
      <span className="min-w-0 flex-1 truncate text-[11px] text-ink-400">{action.description}</span>
      <button
        type="button"
        onClick={() => onGo(action.targetView, action.targetStage)}
        className="pp-btn-secondary shrink-0 text-[11px] px-3 py-1"
      >
        {action.buttonLabel}
      </button>
    </div>
  )
}

export type CurrentWorkPackageItem = { label: string; done: boolean; active: boolean; onClick: () => void }

export function CurrentWorkPackage({ items }: { items: CurrentWorkPackageItem[] }) {
  return (
    <div className="mb-1.5 flex flex-wrap items-center gap-x-1 px-0.5">
      {items.map((item, i) => (
        <span key={item.label} className="flex items-center gap-x-1">
          <button
            type="button"
            onClick={item.onClick}
            className={`text-[11px] transition-colors ${
              item.done
                ? 'text-ink-300 line-through'
                : item.active
                ? 'font-semibold text-ink-700'
                : 'text-ink-300 hover:text-ink-500'
            }`}
          >
            {item.done ? `✓ ${item.label}` : item.label}
          </button>
          {i < items.length - 1 && <span className="text-[10px] text-ink-200">·</span>}
        </span>
      ))}
    </div>
  )
}
