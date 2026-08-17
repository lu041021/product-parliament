import type { HistoryMemoryStatus, HistoryRecordSummary, HistoryRecordType, TaskRecordStatus } from '../types'
import { SkeletonRows, EmptyState, ErrorState } from './StatusViews'

type HistoryPanelProps = {
  items: HistoryRecordSummary[]
  loading: boolean
  error: string
  selectedId: string | null
  statusPendingId: string | null
  memoryStatusById: Partial<Record<string, HistoryMemoryStatus>>
  memoryRelationById: Record<string, string>
  memoryStatusNotice: string
  total: number
  hasMore: boolean
  loadingMore: boolean
  onRefresh: () => void
  onLoadMore: () => void
  onSelect: (recordId: string) => void
  onAppend: (recordId: string) => void
  onContinueAgentParliament: (recordId: string) => void
  onUpdateTaskStatus: (recordId: string, status: TaskRecordStatus) => void
}

const typeLabelMap: Record<HistoryRecordType, string> = {
  idea: '想法 / PRD',
  idea_asset: '想法资产',
  task: '任务',
  coding_prompt: '编码提示词',
  review: '代码审查',
  test_checklist: '测试清单',
  release_review: '版本复盘',
  tech_plan: '技术方案',
  product_memory: '产品记忆',
  product_decision: '产品决策',
}

const taskStatusLabelMap: Record<TaskRecordStatus, string> = {
  todo: 'Todo',
  in_progress: 'In Progress',
  blocked: 'Blocked',
  done: 'Done',
}

function formatTimestamp(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return value
  }
  return date.toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function HistoryPanel({
  items,
  loading,
  error,
  selectedId,
  statusPendingId,
  memoryStatusById,
  memoryRelationById,
  memoryStatusNotice,
  total,
  hasMore,
  loadingMore,
  onRefresh,
  onLoadMore,
  onSelect,
  onAppend,
  onContinueAgentParliament,
  onUpdateTaskStatus,
}: HistoryPanelProps) {
  return (
    <section className="pp-panel-secondary overflow-hidden">
      <div className="flex items-start justify-between gap-4 border-b border-[var(--pp-border)] px-5 py-4">
        <div>
          <div className="pp-label">History</div>
          <h2 className="mt-0.5 text-sm font-semibold text-ink-800">最近记录</h2>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          className="rounded border border-[var(--pp-border)] bg-transparent px-2.5 py-1 text-[11px] text-ink-400 transition hover:border-[var(--pp-accent-border)] hover:text-[var(--pp-accent)]"
        >
          刷新
        </button>
      </div>

      <div className="p-4">
        <div className="space-y-1.5">
          {memoryStatusNotice ? (
            <p
              data-testid="history-memory-status-notice"
              className="rounded-ctrl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-3 py-2 text-xs text-[var(--pp-warning)]"
            >
              {memoryStatusNotice}
            </p>
          ) : null}
          {error ? (
            <ErrorState message={error} onRetry={onRefresh} retryLabel="重新加载" />
          ) : null}
          {loading && !items.length ? <SkeletonRows rows={4} /> : null}
          {!loading && !error && !items.length ? (
            <EmptyState
              title="还没有历史记录"
              hint="生成 PRD、任务或编码提示词后，会自动归档到这里，方便随时回填。"
              action={
                <button
                  type="button"
                  onClick={onRefresh}
                  className="pp-btn-secondary px-2.5 py-1 text-xs"
                >
                  刷新
                </button>
              }
            />
          ) : null}
        </div>

        {items.length ? (
        <div className="overflow-hidden rounded-ctrl border border-[var(--pp-border)]">
        {items.map((item) => {
          const active = selectedId === item.id
          const isTask = item.type === 'task'
          const isAgentParliament = item.history_kind === 'agent_parliament'
          const taskStatus = isTask ? (item.status as TaskRecordStatus) : null
          const memoryStatus = memoryStatusById[item.id]
          const memoryRelation = memoryRelationById[item.id]
          const statusPending = statusPendingId === item.id
          return (
            <div
              key={item.id}
              data-testid={`history-record-${item.id}`}
              className={`pp-archive-item px-4 py-3 ${active ? 'active' : ''}`}
            >
              <div className="flex flex-wrap items-start justify-between gap-1.5">
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-ink-800 leading-5">{item.title}</div>
                  <div className="mt-0.5 flex flex-wrap items-center gap-1.5">
                    <span className="pp-mono">{typeLabelMap[item.type]}</span>
                    {isAgentParliament ? (
                      <span data-testid={`history-thread-${item.id}`} className="pp-mono">
                        {item.parent_record_id ? '继续追问' : '线程起点'}
                      </span>
                    ) : null}
                    {memoryStatus ? (
                      <span
                        data-testid={`history-memory-status-${item.id}`}
                        className={`rounded border px-1 py-0.5 text-[9px] font-medium ${
                          memoryStatus === '已沉淀'
                            ? 'border-green-200 bg-green-50/80 text-green-600'
                            : memoryStatus === '可沉淀'
                              ? 'border-[var(--pp-border)] bg-[var(--pp-surface-2)] text-[var(--pp-warning)]'
                              : 'border-[var(--pp-border)] bg-[var(--pp-surface-2)] text-ink-400'
                        }`}
                      >
                        {memoryStatus}
                      </span>
                    ) : null}
                  </div>
                </div>
                <div className="flex flex-col items-end gap-1">
                  <div className="pp-mono">{formatTimestamp(item.updated_at)}</div>
                  {isTask && taskStatus ? (
                    <span
                      data-testid={`history-status-${item.id}`}
                      className={`rounded border px-1.5 py-0.5 text-[9px] font-medium ${
                        taskStatus === 'done'
                          ? 'border-green-200 bg-green-50/80 text-green-600'
                          : taskStatus === 'in_progress'
                          ? 'border-[var(--pp-border)] bg-[var(--pp-surface-2)] text-[var(--pp-warning)]'
                          : taskStatus === 'blocked'
                          ? 'border-red-200 bg-red-50/80 text-red-500'
                          : 'border-[var(--pp-border)] bg-[var(--pp-surface-2)] text-ink-400'
                      }`}
                    >
                      {taskStatusLabelMap[taskStatus]}
                    </span>
                  ) : (
                    <span
                      data-testid={`history-status-${item.id}`}
                      className="rounded border border-[var(--pp-border)] px-1.5 py-0.5 text-[9px] text-ink-400"
                    >
                      {item.status}
                    </span>
                  )}
                </div>
              </div>

              {item.summary ? (
                <div className="mt-1 text-[11px] leading-4 text-ink-400 line-clamp-2">{item.summary}</div>
              ) : null}

              {memoryRelation ? (
                <div
                  data-testid={`history-memory-relation-${item.id}`}
                  className="mt-1 text-[11px] leading-4 text-ink-400"
                >
                  {memoryRelation}
                </div>
              ) : null}

              <div className="mt-2 flex flex-wrap items-center gap-1">
                <button
                  type="button"
                  onClick={() => onSelect(item.id)}
                  className="rounded border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-2.5 py-1 text-[11px] text-ink-600 transition hover:border-[var(--pp-accent-border)] hover:text-[var(--pp-accent)]"
                >
                  回填
                </button>
                <button
                  type="button"
                  onClick={() => onAppend(item.id)}
                  className="rounded border border-transparent bg-transparent px-2 py-1 text-[11px] text-ink-400 transition hover:text-[var(--pp-accent)]"
                >
                  追加到产品记忆
                </button>
                {isAgentParliament ? (
                  <button
                    type="button"
                    onClick={() => onContinueAgentParliament(item.id)}
                    className="rounded border border-transparent bg-transparent px-2 py-1 text-[11px] text-ink-400 transition hover:text-[var(--pp-accent)]"
                  >
                    继续追问
                  </button>
                ) : null}

                {isTask && taskStatus ? (
                  <div className="ml-auto flex flex-wrap gap-1">
                    {(['todo', 'in_progress', 'done'] as TaskRecordStatus[]).map((status) => (
                      <button
                        key={status}
                        type="button"
                        disabled={statusPending || status === taskStatus}
                        onClick={() => onUpdateTaskStatus(item.id, status)}
                        className="rounded border border-[var(--pp-border)] bg-transparent px-2 py-0.5 text-[10px] text-ink-400 transition hover:border-[var(--pp-accent-border)] hover:text-[var(--pp-accent)] disabled:cursor-not-allowed disabled:opacity-30"
                      >
                        {taskStatusLabelMap[status]}
                      </button>
                    ))}
                  </div>
                ) : null}
              </div>
            </div>
          )
        })}
        </div>
        ) : null}

        {!loading && items.length ? (
          <div className="flex items-center justify-between gap-3 pt-2.5">
            <span className="pp-mono text-ink-300">
              {items.length} / {total}
            </span>
            {hasMore ? (
              <button
                type="button"
                data-testid="history-load-more"
                onClick={onLoadMore}
                disabled={loadingMore}
                className="rounded border border-[var(--pp-border)] bg-transparent px-3 py-1 text-[11px] text-ink-400 transition hover:border-[var(--pp-accent-border)] hover:text-[var(--pp-accent)] disabled:cursor-not-allowed disabled:opacity-40"
              >
                {loadingMore ? '加载中…' : '更多'}
              </button>
            ) : (
              <span className="pp-mono text-ink-300">已全部加载</span>
            )}
          </div>
        ) : null}
      </div>
    </section>
  )
}

