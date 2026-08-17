import type { SpecToTasksRequest } from '../api'
import { renderArray } from './ArrayList'
import { MarkdownOutput } from './MarkdownOutput'
import { NextActionBanner } from './NextActionBanner'
import { extractHistoryEnvelope } from '../historyHelpers'
import type { TaskStatusFilter } from '../hooks/useHistoryCollectionsState'
import type { HistoryRecordDetail, HistoryRecordSummary, SpecToTasksData, TaskRecordStatus } from '../types'
import { formatTimestamp, normalizeTaskStatus, taskStatusFilterOptions, taskStatusLabelMap } from '../utils/workspaceDisplay'

type TaskPanelProps = {
  loading: boolean
  error: string
  items: HistoryRecordSummary[]
  selectedId: string | null
  selectedTask: HistoryRecordDetail | null
  selectedLoading: boolean
  selectedError: string
  statusPendingId: string | null
  filter: TaskStatusFilter
  onRefresh: () => void
  onFilterChange: (status: TaskStatusFilter) => void
  onSelect: (recordId: string) => void
  onUpdateTaskStatus: (recordId: string, status: TaskRecordStatus) => void
}

export function TaskPanel({
  loading,
  error,
  items,
  selectedId,
  selectedTask,
  selectedLoading,
  selectedError,
  statusPendingId,
  filter,
  onRefresh,
  onFilterChange,
  onSelect,
  onUpdateTaskStatus,
}: TaskPanelProps) {
  const selectedEnvelope = selectedTask
    ? extractHistoryEnvelope<SpecToTasksRequest, SpecToTasksData>(selectedTask)
    : null
  const selectedRequest = selectedEnvelope?.request
  const selectedResponse = selectedEnvelope?.response
  const selectedTasks = selectedResponse?.tasks ?? []
  const selectedStatus = selectedTask ? normalizeTaskStatus(selectedTask.status) : 'todo'

  return (
    <section className="pp-card overflow-hidden">
      <div className="flex items-start justify-between gap-4 border-b border-[var(--pp-border)] px-5 py-4">
        <div>
          <div className="pp-label text-[var(--pp-accent)]">Task</div>
          <h2 className="mt-1 text-lg font-semibold text-ink-900">任务工作台</h2>
          <p className="mt-2 text-sm leading-6 text-ink-600">
            从历史记录里查看任务拆解、来源 PRD、关联 memory 和当前推进状态。
          </p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          className="rounded-md border border-[var(--pp-border)] bg-white/80 px-2.5 py-1 text-xs font-medium text-ink-600 transition hover:border-[var(--pp-accent-border)] hover:text-[var(--pp-accent)]"
        >
          刷新任务
        </button>
      </div>

      <div className="space-y-5 p-5">
        {error ? <p className="text-sm text-red-700">{error}</p> : null}

        <div className="grid gap-3 rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4 md:grid-cols-[minmax(0,1fr)_200px] md:items-end">
          <div>
            <div className="text-sm font-semibold text-ink-900">任务列表</div>
            <p className="mt-1 text-xs leading-6 text-ink-500">按 task 历史记录筛选，点击查看来源和细节。</p>
          </div>
          <label className="block text-sm text-ink-700">
            <span className="mb-2 block font-medium">状态筛选</span>
            <select
              value={filter}
              onChange={(event) => onFilterChange(event.target.value as TaskStatusFilter)}
              className="w-full rounded-xl border border-[var(--pp-border)] bg-white px-3 py-2 outline-none transition focus:border-[var(--pp-accent-border)]"
            >
              {taskStatusFilterOptions.map((option) => (
                <option key={option.label} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="grid gap-5 xl:grid-cols-[minmax(0,0.92fr)_minmax(0,1.08fr)]">
          <div className="space-y-3">
            {loading ? <p className="text-sm text-ink-600">正在加载任务记录...</p> : null}
            {!loading && !items.length ? <p className="text-sm text-ink-600">当前筛选下没有任务记录。</p> : null}

            {items.map((item) => {
              const active = selectedId === item.id
              const status = normalizeTaskStatus(item.status)
              return (
                <button
                  key={item.id}
                  type="button"
                  data-testid={`task-record-${item.id}`}
                  onClick={() => onSelect(item.id)}
                  className={`w-full rounded-xl border p-4 text-left transition ${
                    active ? 'border-[var(--pp-accent-border)] bg-[var(--pp-accent-soft)]' : 'border-[var(--pp-accent-border)]/60 bg-[var(--pp-accent-soft)] hover:border-[var(--pp-accent-border)]/70'
                  }`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="truncate text-sm font-semibold text-ink-900">{item.title}</div>
                      <div className="mt-1 text-xs text-ink-500">{taskStatusLabelMap[status]} · {formatTimestamp(item.updated_at)}</div>
                    </div>
                    <span
                      data-testid={`task-status-${item.id}`}
                      className="pp-relay"
                    >
                      {taskStatusLabelMap[status]}
                    </span>
                  </div>
                  <div className="mt-2 text-sm leading-6 text-ink-600">{item.summary || '暂无摘要'}</div>
                </button>
              )
            })}
          </div>

          <div className="space-y-4 rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
            {selectedId ? (
              selectedLoading ? (
                <p className="text-sm text-ink-600">正在加载任务详情...</p>
              ) : selectedError ? (
                <p className="text-sm text-red-700">{selectedError}</p>
              ) : selectedTask ? (
                <div className="space-y-4" data-testid="task-detail">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="text-sm font-semibold text-ink-900">{selectedTask.title}</div>
                      <div className="mt-1 text-xs text-ink-500">
                        {selectedStatus} · {formatTimestamp(selectedTask.updated_at)}
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {(['todo', 'in_progress', 'done'] as TaskRecordStatus[]).map((status) => (
                        <button
                          key={status}
                          type="button"
                          disabled={statusPendingId === selectedTask.id || status === selectedStatus}
                          onClick={() => onUpdateTaskStatus(selectedTask.id, status)}
                          className="rounded-md border border-[var(--pp-border)] bg-white/80 px-2.5 py-1 text-xs font-medium text-ink-600 transition hover:border-[var(--pp-accent-border)] hover:text-[var(--pp-accent)] disabled:cursor-not-allowed disabled:opacity-40"
                        >
                          {taskStatusLabelMap[status]}
                        </button>
                      ))}
                    </div>
                  </div>

                  {selectedResponse?.next_action ? <NextActionBanner text={selectedResponse.next_action} /> : null}

                  <div className="grid gap-3 md:grid-cols-2">
                    <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4" data-testid="task-source-prd">
                      <div className="text-sm font-semibold text-ink-900">来源 PRD</div>
                      <textarea
                        readOnly
                        data-testid="task-source-prd-textarea"
                        value={selectedRequest?.prd || selectedTask.source_input || '暂无来源 PRD'}
                        className="mt-3 min-h-[180px] w-full rounded-lg border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-4 py-3 text-sm leading-6 text-ink-700 outline-none"
                      />
                    </div>
                    <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4" data-testid="task-source-memory">
                      <div className="text-sm font-semibold text-ink-900">关联上下文</div>
                      <textarea
                        readOnly
                        data-testid="task-source-memory-textarea"
                        value={selectedRequest?.product_memory || selectedTask.product_memory || '暂无关联上下文'}
                        className="mt-3 min-h-[180px] w-full rounded-lg border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-4 py-3 text-sm leading-6 text-ink-700 outline-none"
                      />
                    </div>
                  </div>

                  <div className="space-y-3 rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                    <div className="text-sm font-semibold text-ink-900">生成结果</div>
                    <MarkdownOutput value={selectedTask.generated_markdown} />
                  </div>

                  {selectedTasks.length ? (
                    <div className="space-y-3">
                      <div className="text-sm font-semibold text-ink-900">拆解任务</div>
                      {selectedTasks.map((task) => (
                        <article key={`${selectedTask.id}-${task.id}`} className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
                          <div className="text-sm font-semibold text-ink-900">
                            {task.id}. {task.title}
                          </div>
                          <div className="mt-1 text-sm leading-6 text-ink-600">{task.goal}</div>
                          <div className="mt-3 grid gap-3 md:grid-cols-2">
                            <div>
                              <div className="text-xs font-semibold uppercase tracking-[0.18em] text-ink-500">相关文件</div>
                              {renderArray(task.affected_files, '无')}
                            </div>
                            <div>
                              <div className="text-xs font-semibold uppercase tracking-[0.18em] text-ink-500">验收标准</div>
                              {renderArray(task.acceptance_criteria, '无')}
                            </div>
                          </div>
                          {task.coding_prompt ? <p className="mt-3 text-xs leading-6 text-ink-500">{task.coding_prompt}</p> : null}
                        </article>
                      ))}
                    </div>
                  ) : null}
                </div>
              ) : null
            ) : (
              <p className="text-sm text-ink-600">从左侧选择一个任务记录，查看来源、上下文和拆解结果。</p>
            )}
          </div>
        </div>
      </div>
    </section>
  )
}
