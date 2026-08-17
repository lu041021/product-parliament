import type { IdeaAssetStatus, HistoryRecordDetail, HistoryRecordSummary } from '../types'
import { formatTimestamp, ideaAssetStatusLabel } from '../utils/workspaceDisplay'

type IdeaPanelProps = {
  loading: boolean
  error: string
  message: string
  savePending: boolean
  statusPendingId: string | null
  items: HistoryRecordSummary[]
  selectedId: string | null
  selectedIdea: HistoryRecordDetail | null
  selectedLoading: boolean
  selectedError: string
  draftTitle: string
  draftDescription: string
  onDraftTitleChange: (value: string) => void
  onDraftDescriptionChange: (value: string) => void
  onCreate: () => void
  onSelect: (recordId: string) => void
  onPromote: (recordId: string) => void
  onUpdateStatus: (recordId: string, status: IdeaAssetStatus) => void
}

export function IdeaPanel({
  loading,
  error,
  message,
  savePending,
  statusPendingId,
  items,
  selectedId,
  selectedIdea,
  selectedLoading,
  selectedError,
  draftTitle,
  draftDescription,
  onDraftTitleChange,
  onDraftDescriptionChange,
  onCreate,
  onSelect,
  onPromote,
  onUpdateStatus,
}: IdeaPanelProps) {
  const selectedStatus = selectedIdea?.status as IdeaAssetStatus | undefined
  const isDrafting = !selectedId

  return (
    <div className="flex min-h-[520px] overflow-hidden rounded-lg border border-[var(--pp-border)] bg-white">
      {/* Left: Idea Inbox */}
      <div className="flex w-[200px] shrink-0 flex-col border-r border-[var(--pp-border)]">
        <div className="border-b border-[var(--pp-border)] px-3 py-2.5 flex items-center justify-between">
          <span className="pp-label">Inbox</span>
          <span className="text-[10px] text-ink-300">{items.length}</span>
        </div>

        <div className="flex-1 overflow-y-auto">
          {loading ? <p className="px-3 py-3 text-[11px] text-ink-400">加载中…</p> : null}
          {!loading && !items.length ? (
            <p className="px-3 py-4 text-[11px] text-ink-400">空，在右侧新建。</p>
          ) : null}

          {items.map((item) => {
            const active = selectedId === item.id
            const ideaStatus = item.status as IdeaAssetStatus
            return (
              <div
                key={item.id}
                data-testid={`idea-record-${item.id}`}
                className={`group relative cursor-pointer select-none border-b border-[var(--pp-border)] transition-colors ${
                  active ? 'bg-[var(--pp-surface-3)]' : 'hover:bg-[var(--pp-surface-2)]'
                }`}
                onClick={() => onSelect(item.id)}
              >
                {active && <span className="absolute left-0 top-0 h-full w-[2px] bg-[var(--pp-accent)]" />}
                <div className="px-3 py-2">
                  <div className="truncate text-[12px] font-medium leading-5 text-ink-800">{item.title}</div>
                  <div className="mt-0.5 flex items-center justify-between gap-1">
                    <span className="text-[10px] text-ink-400">{ideaAssetStatusLabel(ideaStatus)}</span>
                    <span className="pp-mono text-[10px]">{formatTimestamp(item.updated_at)}</span>
                  </div>
                </div>
                {/* Hover actions — visible only on hover */}
                <div className="flex items-center gap-0.5 px-3 pb-1.5 opacity-0 group-hover:opacity-100 transition-opacity">
                  <button
                    type="button"
                    onClick={(e) => { e.stopPropagation(); onPromote(item.id) }}
                    className="rounded px-1.5 py-0.5 text-[10px] text-[var(--pp-accent)] hover:bg-[var(--pp-accent-soft)] transition-colors"
                  >
                    带入 PRD
                  </button>
                  <button
                    type="button"
                    disabled={statusPendingId === item.id}
                    onClick={(e) => {
                      e.stopPropagation()
                      if (window.confirm('将这个想法移出当前列表，但不会永久删除，可在历史记录中找回。继续吗？')) {
                        onUpdateStatus(item.id, 'parked')
                      }
                    }}
                    className="rounded px-1.5 py-0.5 text-[10px] text-ink-300 hover:text-red-500 transition-colors disabled:opacity-40"
                  >
                    归档
                  </button>
                </div>
              </div>
            )
          })}
        </div>

        {/* Bottom: quick add — always visible */}
        <div className="border-t border-[var(--pp-border)] px-3 py-2">
          {message ? <p className="mb-1.5 text-[10px] text-ink-500">{message}</p> : null}
          {error ? <p className="mb-1.5 text-[10px] text-red-500">{error}</p> : null}
          <input
            value={draftTitle}
            onChange={(event) => onDraftTitleChange(event.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && draftTitle.trim()) onCreate() }}
            className="w-full rounded border border-[var(--pp-border)] bg-white px-2.5 py-1.5 text-[12px] text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)] placeholder:text-ink-300"
            placeholder="例如：个人产品想法池"
          />
          <button
            type="button"
            onClick={onCreate}
            disabled={savePending || !draftTitle.trim()}
            className="mt-1.5 w-full rounded border border-[var(--pp-border)] py-1 text-[11px] text-ink-600 transition hover:border-[var(--pp-accent-border)] hover:text-ink-800 disabled:opacity-35"
          >
            {savePending ? '保存中…' : '保存想法'}
          </button>
        </div>
      </div>

      {/* Right: Idea Editor */}
      <div className="flex flex-1 flex-col overflow-hidden">
        {isDrafting ? (
          /* Empty state — no idea selected yet */
          <div className="flex flex-1 flex-col items-center justify-center p-8 text-center">
            <div className="text-[13px] font-medium text-ink-500">选择一个想法</div>
            <div className="mt-1 text-[11px] text-ink-300">或在左侧新建，Enter 快速保存</div>
            <div className="mt-6 w-full max-w-sm">
              <label className="block">
                <span className="pp-field-label text-left block mb-1">描述（可选）</span>
                <textarea
                  value={draftDescription}
                  onChange={(event) => onDraftDescriptionChange(event.target.value)}
                  rows={4}
                  className="w-full resize-none rounded-md border border-[var(--pp-border)] bg-white px-3 py-2 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)]"
                  placeholder="记录这个想法想解决什么问题、为什么现在值得做。"
                />
              </label>
            </div>
          </div>
        ) : selectedLoading ? (
          <div className="flex flex-1 items-center justify-center">
            <p className="text-[12px] text-ink-400">加载中…</p>
          </div>
        ) : selectedError ? (
          <div className="p-5">
            <p className="text-sm text-red-600">{selectedError}</p>
          </div>
        ) : selectedIdea ? (
          /* Selected idea detail */
          <div className="flex flex-1 flex-col overflow-hidden" data-testid="idea-detail">
            {/* Header: title + primary action */}
            <div className="border-b border-[var(--pp-border)] px-5 py-3">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="truncate text-[14px] font-semibold leading-5 text-ink-900">{selectedIdea.title}</div>
                  <div className="mt-1 flex items-center gap-2">
                    {/* Status selector — inline segmented */}
                    <div className="flex items-center gap-0.5">
                      {(['inbox', 'reviewing', 'ready', 'parked'] as IdeaAssetStatus[]).map((status) => (
                        <button
                          key={status}
                          type="button"
                          disabled={statusPendingId === selectedIdea.id}
                          onClick={() => status !== selectedStatus && onUpdateStatus(selectedIdea.id, status)}
                          className={`rounded px-2 py-0.5 text-[10px] transition ${
                            status === selectedStatus
                              ? 'bg-ink-800 text-white font-medium'
                              : 'text-ink-400 hover:text-ink-700'
                          } disabled:cursor-not-allowed`}
                        >
                          {ideaAssetStatusLabel(status)}
                        </button>
                      ))}
                    </div>
                    <span className="pp-mono text-[10px] text-ink-300">{formatTimestamp(selectedIdea.updated_at)}</span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => onPromote(selectedIdea.id)}
                  className="pp-btn-primary shrink-0 px-3 py-1.5 text-[11px]"
                >
                  带入想法转 PRD
                </button>
              </div>
            </div>

            {/* Content: readonly textarea — the main workspace surface */}
            <div className="flex-1 overflow-auto p-5">
              <textarea
                readOnly
                data-testid="idea-detail-textarea"
                value={selectedIdea.source_input || '（暂无描述）'}
                className="h-full min-h-[280px] w-full resize-none rounded-md border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-4 py-3 text-sm leading-6 text-ink-700 outline-none"
              />
            </div>

            {/* Footer: description for new idea — collapsed input */}
            <div className="border-t border-[var(--pp-border)] px-5 py-2">
              <textarea
                value={draftDescription}
                onChange={(event) => onDraftDescriptionChange(event.target.value)}
                rows={1}
                className="w-full resize-none rounded border border-transparent bg-transparent px-0 py-1 text-[12px] leading-5 text-ink-500 outline-none transition hover:border-[var(--pp-border)] focus:border-[var(--pp-border)] focus:bg-white focus:px-2"
                placeholder="记录这个想法想解决什么问题、为什么现在值得做。"
              />
            </div>
          </div>
        ) : (
          <div className="flex flex-1 items-center justify-center">
            <p className="text-[12px] text-ink-400">从左侧选择一个想法</p>
          </div>
        )}
      </div>
    </div>
  )
}
