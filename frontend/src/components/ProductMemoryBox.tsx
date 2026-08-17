import type {
  MemoryConflictItem,
  ProductMemoryCategory,
  ProductMemoryItemDetail,
  ProductMemoryItemSummary,
  ProductMemoryScope,
  ProductMemoryStatus,
} from '../types'
import { SkeletonRows, EmptyState, ErrorState } from './StatusViews'

type ProductMemoryBoxProps = {
  aggregateValue: string
  collapsed: boolean
  loading: boolean
  error: string
  savePending: boolean
  message: string
  items: ProductMemoryItemSummary[]
  selectedItemId: string | null
  selectedItem: ProductMemoryItemDetail | null
  selectedSourceSummary: string
  editorMode: 'create' | 'edit'
  filters: {
    category: ProductMemoryCategory | ''
    status: ProductMemoryStatus | ''
    pinned: 'all' | 'pinned' | 'unpinned'
    tag: string
  }
  draft: {
    title: string
    category: ProductMemoryCategory
    content: string
    tagsText: string
    pinned: boolean
    scope: ProductMemoryScope
  }
  appendText: string
  mergeSelectedIds: string[]
  mergeTitle: string
  mergeCategory: ProductMemoryCategory
  conflictWarning: string
  conflictItems: MemoryConflictItem[]
  onConflictDismiss: () => void
  onConflictProceed: () => void
  onToggle: () => void
  onRefresh: () => void
  onCreateNew: () => void
  onSelectItem: (itemId: string) => void
  onToggleMergeSelection: (itemId: string) => void
  onFilterChange: <TKey extends 'category' | 'status' | 'pinned' | 'tag'>(
    key: TKey,
    value: ProductMemoryBoxProps['filters'][TKey],
  ) => void
  onDraftChange: <TKey extends 'title' | 'category' | 'content' | 'tagsText' | 'pinned' | 'scope'>(
    key: TKey,
    value: ProductMemoryBoxProps['draft'][TKey],
  ) => void
  onAppendTextChange: (value: string) => void
  onMergeTitleChange: (value: string) => void
  onMergeCategoryChange: (value: ProductMemoryCategory) => void
  onSave: () => void
  onAppend: () => void
  onArchive: () => void
  onMarkStale: () => void
  onDelete: () => void
  onMerge: () => void
}

const categoryOptions: Array<{ value: ProductMemoryCategory; label: string }> = [
  { value: 'product_positioning', label: '产品定位' },
  { value: 'tech_stack', label: '技术栈' },
  { value: 'architecture_rule', label: '架构规则' },
  { value: 'api_contract', label: 'API 约定' },
  { value: 'ui_rule', label: 'UI 规则' },
  { value: 'decision', label: '产品决策' },
  { value: 'risk', label: '风险' },
  { value: 'release_note', label: '发布说明' },
  { value: 'todo', label: '待办' },
]

function categoryLabel(category: ProductMemoryCategory): string {
  return categoryOptions.find((item) => item.value === category)?.label ?? category
}

function scopeLabel(scope: ProductMemoryScope): string {
  return scope === 'project' ? '项目' : '全局'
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

export function ProductMemoryBox({
  aggregateValue,
  collapsed,
  loading,
  error,
  savePending,
  message,
  items,
  selectedItemId,
  selectedItem,
  selectedSourceSummary,
  editorMode,
  filters,
  draft,
  appendText,
  mergeSelectedIds,
  mergeTitle,
  mergeCategory,
  conflictWarning,
  conflictItems,
  onConflictDismiss,
  onConflictProceed,
  onToggle,
  onRefresh,
  onCreateNew,
  onSelectItem,
  onToggleMergeSelection,
  onFilterChange,
  onDraftChange,
  onAppendTextChange,
  onMergeTitleChange,
  onMergeCategoryChange,
  onSave,
  onAppend,
  onArchive,
  onMarkStale,
  onDelete,
  onMerge,
}: ProductMemoryBoxProps) {
  return (
    <section className="pp-panel-secondary overflow-hidden">
      <div className="flex w-full items-start justify-between gap-4 border-b border-[var(--pp-border)] px-4 py-3">
        <button type="button" onClick={onToggle} className="text-left">
          <div className="pp-label">Product Memory</div>
          <h2 className="mt-0.5 text-[12px] font-semibold text-ink-700">结构化项目记忆</h2>
        </button>
        <div className="flex flex-wrap items-center gap-1">
          <button
            type="button"
            onClick={onRefresh}
            className="rounded px-2 py-1 text-[11px] text-ink-400 transition hover:text-ink-700"
          >
            刷新
          </button>
          <button
            type="button"
            onClick={onCreateNew}
            className="rounded border border-[var(--pp-border)] bg-white px-2 py-1 text-[11px] text-ink-600 transition hover:border-[var(--pp-border-strong)] hover:text-ink-800"
          >
            新建条目
          </button>
          <button
            type="button"
            onClick={onToggle}
            className="rounded px-2 py-1 text-[11px] text-ink-400 hover:text-ink-600"
          >
            {collapsed ? '展开' : '收起'}
          </button>
        </div>
      </div>

      {!collapsed ? (
        <div className="space-y-5 p-5">
          {message ? (
            <p className="pp-success-cue" role="status">
              <span className="pp-success-dot" aria-hidden="true" />
              {message}
            </p>
          ) : null}
          {error ? <ErrorState message={error} onRetry={onRefresh} retryLabel="重新加载" /> : null}

          {/* 冲突警告 */}
          {conflictWarning ? (
            <div
              data-testid="memory-conflict-warning"
              className="rounded-card border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4"
            >
              <div className="text-sm font-semibold text-ink-700">{conflictWarning}</div>
              {conflictItems.length > 0 ? (
                <ul className="mt-2 space-y-1">
                  {conflictItems.map((c) => (
                    <li key={c.id} className="text-xs text-ink-600">
                      · {c.title}（{categoryLabel(c.category)}）
                      {c.pinned ? ' · Pinned' : ''}
                    </li>
                  ))}
                </ul>
              ) : null}
              <div className="mt-3 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={onConflictProceed}
                  className="rounded-ctrl bg-[var(--pp-accent)] px-4 py-1.5 text-xs font-medium text-white transition hover:bg-[var(--pp-accent-hover)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--pp-accent-border)]"
                >
                  仍然保存新 Memory
                </button>
                <button
                  type="button"
                  onClick={onConflictDismiss}
                  className="rounded-ctrl border border-[var(--pp-border)] bg-white px-4 py-1.5 text-xs font-medium text-ink-700 transition hover:border-[var(--pp-accent-border)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--pp-accent-border)]"
                >
                  取消
                </button>
              </div>
            </div>
          ) : null}

          <div>
            <div className="mb-2 pp-label text-ink-500">当前生成上下文汇总</div>
            <textarea
              readOnly
              value={aggregateValue}
              className="min-h-[160px] w-full rounded-card border border-[var(--pp-border)] bg-white/90 px-4 py-3 text-xs leading-6 text-ink-600 outline-none pp-scrollbar"
              placeholder="还没有可用的结构化记忆条目。"
            />
          </div>

          <div className="grid gap-3 rounded-card border border-[var(--pp-border)] bg-[var(--pp-surface-2)]/40 p-3 md:grid-cols-4">
            <label className="block text-sm text-ink-700">
              <span className="mb-1.5 block text-xs font-medium text-ink-500">Category</span>
              <select
                value={filters.category}
                onChange={(event) => onFilterChange('category', event.target.value as ProductMemoryCategory | '')}
                className="w-full rounded-ctrl border border-[var(--pp-border)] bg-white/80 px-3 py-2 text-sm outline-none transition focus:border-[var(--pp-accent-border)]"
              >
                <option value="">全部分类</option>
                {categoryOptions.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-sm text-ink-700">
              <span className="mb-1.5 block text-xs font-medium text-ink-500">状态</span>
              <select
                value={filters.status}
                onChange={(event) => onFilterChange('status', event.target.value as ProductMemoryStatus | '')}
                className="w-full rounded-ctrl border border-[var(--pp-border)] bg-white/80 px-3 py-2 text-sm outline-none transition focus:border-[var(--pp-accent-border)]"
              >
                <option value="">全部状态</option>
                <option value="active">Active</option>
                <option value="stale">Stale（疑似过期）</option>
                <option value="archived">Archived</option>
              </select>
            </label>
            <label className="block text-sm text-ink-700">
              <span className="mb-1.5 block text-xs font-medium text-ink-500">Pinned</span>
              <select
                value={filters.pinned}
                onChange={(event) => onFilterChange('pinned', event.target.value as 'all' | 'pinned' | 'unpinned')}
                className="w-full rounded-ctrl border border-[var(--pp-border)] bg-white/80 px-3 py-2 text-sm outline-none transition focus:border-[var(--pp-accent-border)]"
              >
                <option value="all">全部</option>
                <option value="pinned">仅 Pinned</option>
                <option value="unpinned">仅未 Pinned</option>
              </select>
            </label>
            <label className="block text-sm text-ink-700">
              <span className="mb-1.5 block text-xs font-medium text-ink-500">Tag</span>
              <input
                value={filters.tag}
                onChange={(event) => onFilterChange('tag', event.target.value)}
                className="w-full rounded-ctrl border border-[var(--pp-border)] bg-white/80 px-3 py-2 text-sm outline-none transition focus:border-[var(--pp-accent-border)]"
                placeholder="按单个 tag 过滤"
              />
            </label>
          </div>

          {mergeSelectedIds.length >= 2 ? (
            <div className="space-y-3 rounded-card border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
              <div className="pp-label text-ink-500">合并选中的 Memory 条目</div>
              <div className="grid gap-3 md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_auto]">
                <input
                  value={mergeTitle}
                  onChange={(event) => onMergeTitleChange(event.target.value)}
                  className="rounded-ctrl border border-[var(--pp-border)] bg-white/80 px-3 py-2 text-sm outline-none transition focus:border-[var(--pp-accent-border)]"
                  placeholder="合并后的条目标题"
                />
                <select
                  value={mergeCategory}
                  onChange={(event) => onMergeCategoryChange(event.target.value as ProductMemoryCategory)}
                  className="rounded-ctrl border border-[var(--pp-border)] bg-white/80 px-3 py-2 text-sm outline-none transition focus:border-[var(--pp-accent-border)]"
                >
                  {categoryOptions.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={onMerge}
                  disabled={savePending}
                  data-testid="merge-memory-items-button"
                  className="rounded-ctrl bg-ink-900 px-4 py-2 text-sm font-semibold text-white transition hover:bg-ink-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--pp-accent-border)] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {savePending ? '处理中' : '合并选中'}
                </button>
              </div>
            </div>
          ) : null}

          <div className="grid gap-5 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
            <div className="space-y-2">
              <div className="pp-label text-ink-400">Memory 条目</div>
              {loading && !items.length ? <SkeletonRows rows={3} /> : null}
              {!loading && !error && !items.length ? (
                <EmptyState
                  title="还没有可用的产品记忆"
                  hint="沉淀一条产品决策或约束后，系统会在后续 PRD、任务和编码提示词中自动带上它。"
                  action={
                    <button type="button" onClick={onCreateNew} className="pp-btn-secondary px-2.5 py-1 text-xs">
                      新建条目
                    </button>
                  }
                />
              ) : null}
              {items.length ? (
              <div className="overflow-hidden rounded-ctrl border border-[var(--pp-border)]">
              {items.map((item) => {
                const active = selectedItemId === item.id
                const checked = mergeSelectedIds.includes(item.id)
                return (
                  <div
                    key={item.id}
                    data-testid={`memory-item-${item.id}`}
                    className={`pp-archive-item px-3 py-2.5 ${active ? 'active' : ''}`}
                  >
                    <div className="flex items-start gap-2">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => onToggleMergeSelection(item.id)}
                        className="mt-1 h-3.5 w-3.5 rounded border-[var(--pp-border)]"
                      />
                      <button type="button" onClick={() => onSelectItem(item.id)} className="min-w-0 flex-1 text-left">
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="truncate text-sm font-semibold text-ink-900">{item.title}</div>
                            <div className="mt-0.5 flex flex-wrap items-center gap-1.5">
                              <span className={`text-[11px] ${item.status === 'archived' ? 'line-through text-ink-300' : item.status === 'stale' ? 'text-[var(--pp-warning)]' : 'text-ink-400'}`}>
                                {categoryLabel(item.category)}
                              </span>
                              {item.status !== 'active' ? (
                                <span className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                                  item.status === 'archived' ? 'bg-[var(--pp-surface-3)] text-ink-400' : 'bg-[var(--pp-surface-3)] border border-[var(--pp-border)] text-[var(--pp-warning)]'
                                }`}>
                                  {item.status === 'stale' ? '⚠ stale' : 'archived'}
                                </span>
                              ) : null}
                              {item.pinned ? (
                                <span className="text-[10px] text-ink-400">◆</span>
                              ) : null}
                              <span
                                data-testid={`memory-scope-${item.id}`}
                                className="text-[10px] text-ink-400"
                              >
                                {scopeLabel(item.scope)}
                              </span>
                            </div>
                          </div>
                          <div className="pp-mono shrink-0">{formatTimestamp(item.updated_at)}</div>
                        </div>
                        {item.summary ? (
                          <div className="mt-1.5 text-xs leading-5 text-ink-500 line-clamp-2">{item.summary}</div>
                        ) : null}
                        {item.tags.length ? (
                          <div className="mt-1.5 flex flex-wrap gap-1">
                            {item.tags.map((tag) => (
                              <span
                                key={`${item.id}-${tag}`}
                                className="rounded border border-[var(--pp-border)] bg-white/70 px-1.5 py-0.5 text-[10px] text-ink-500"
                              >
                                {tag}
                              </span>
                            ))}
                          </div>
                        ) : null}
                      </button>
                    </div>
                  </div>
                )
              })}
              </div>
              ) : null}
            </div>

            <div className="space-y-4 rounded-ctrl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] p-4">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <div className="text-xs font-semibold text-ink-700">
                    {editorMode === 'create' ? '新建 Memory 条目' : '编辑 Memory 条目'}
                  </div>
                  <div className="mt-0.5 text-[11px] text-ink-400">
                    {selectedItem
                      ? '可先查看来源，再决定编辑、追加或归档'
                      : '手动新建，或从历史沉淀后编辑'}
                  </div>
                </div>
              </div>

              {selectedItem ? (
                <div
                  data-testid="memory-source-details"
                  className="rounded-ctrl border border-[var(--pp-border)] bg-white/90 p-3"
                >
                  <div className="pp-label text-ink-400">Source</div>
                  <div data-testid="memory-source-summary" className="mt-1.5 text-sm font-medium text-ink-900">
                    {selectedSourceSummary}
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-3">
                    <span className="pp-mono">来源类型：{selectedItem.source_type || 'manual'}</span>
                    <span className="pp-mono">来源记录 ID：{selectedItem.source_record_id || '无来源记录 ID'}</span>
                    <span className={`pp-mono ${selectedItem.scope === 'project' ? 'text-blue-600' : ''}`}>
                      范围：{scopeLabel(selectedItem.scope)}
                    </span>
                  </div>
                </div>
              ) : null}

              <label className="block text-sm text-ink-700">
                <span className="mb-1.5 block text-xs font-medium text-ink-600">标题</span>
                <input
                  value={draft.title}
                  onChange={(event) => onDraftChange('title', event.target.value)}
                  className="w-full rounded-ctrl border border-[var(--pp-border)] bg-white/80 px-3 py-2 text-sm outline-none transition focus:border-[var(--pp-accent-border)] focus:ring-2 focus:ring-[var(--pp-accent-soft)]"
                  placeholder="例如：当前技术栈约束"
                />
              </label>

              <div className="grid gap-3 md:grid-cols-3">
                <label className="block text-sm text-ink-700">
                  <span className="mb-1.5 block text-xs font-medium text-ink-600">分类</span>
                  <select
                    value={draft.category}
                    onChange={(event) => onDraftChange('category', event.target.value as ProductMemoryCategory)}
                    className="w-full rounded-ctrl border border-[var(--pp-border)] bg-white/80 px-3 py-2 text-sm outline-none transition focus:border-[var(--pp-accent-border)]"
                  >
                    {categoryOptions.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block text-sm text-ink-700">
                  <span className="mb-1.5 block text-xs font-medium text-ink-600">Tags</span>
                  <input
                    value={draft.tagsText}
                    onChange={(event) => onDraftChange('tagsText', event.target.value)}
                    className="w-full rounded-ctrl border border-[var(--pp-border)] bg-white/80 px-3 py-2 text-sm outline-none transition focus:border-[var(--pp-accent-border)]"
                    placeholder="逗号分隔，例如 API, FastAPI"
                  />
                </label>
                <label className="block text-sm text-ink-700">
                  <span className="mb-1.5 block text-xs font-medium text-ink-600">作用范围</span>
                  <select
                    value={draft.scope}
                    onChange={(event) => onDraftChange('scope', event.target.value as ProductMemoryScope)}
                    className="w-full rounded-ctrl border border-[var(--pp-border)] bg-white/80 px-3 py-2 text-sm outline-none transition focus:border-[var(--pp-accent-border)]"
                  >
                    <option value="global">全局</option>
                    <option value="project">项目</option>
                  </select>
                </label>
              </div>

              <label className="block text-sm text-ink-700">
                <span className="mb-1.5 block text-xs font-medium text-ink-600">内容</span>
                <textarea
                  value={draft.content}
                  onChange={(event) => onDraftChange('content', event.target.value)}
                  className="min-h-[200px] w-full rounded-ctrl border border-[var(--pp-border)] bg-white/80 px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)] focus:ring-2 focus:ring-[var(--pp-accent-soft)]"
                  placeholder="写入会被后续生成链路自动带入的长期上下文。"
                />
              </label>

              <label className="flex items-center gap-2 text-sm text-ink-700">
                <input
                  type="checkbox"
                  checked={draft.pinned}
                  onChange={(event) => onDraftChange('pinned', event.target.checked)}
                  className="h-4 w-4 rounded border-[var(--pp-border)]"
                />
                <span className="text-xs text-ink-600">Pinned：始终优先出现在汇总上下文前面</span>
              </label>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={onSave}
                  disabled={savePending || !draft.content.trim()}
                  className="rounded-ctrl bg-ink-900 px-4 py-2 text-sm font-semibold text-white transition hover:bg-ink-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--pp-accent-border)] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {savePending ? '处理中' : editorMode === 'create' ? '保存条目' : '更新条目'}
                </button>
                <button
                  type="button"
                  onClick={onArchive}
                  disabled={savePending || editorMode === 'create' || !selectedItem}
                  className="rounded-ctrl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-4 py-2 text-sm font-medium text-ink-600 transition hover:border-[var(--pp-accent-border)] hover:text-[var(--pp-accent)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--pp-accent-border)] disabled:cursor-not-allowed disabled:opacity-40"
                >
                  归档
                </button>
                <button
                  type="button"
                  onClick={onMarkStale}
                  disabled={savePending || editorMode === 'create' || !selectedItem}
                  data-testid="mark-stale-button"
                  className="rounded-ctrl border border-[var(--pp-border)] bg-[var(--pp-surface-2)]/50 px-4 py-2 text-sm font-medium text-[var(--pp-warning)] transition hover:border-[var(--pp-border-strong)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--pp-accent-border)] disabled:cursor-not-allowed disabled:opacity-40"
                >
                  标记过期
                </button>
                <button
                  type="button"
                  onClick={onDelete}
                  disabled={savePending || editorMode === 'create' || !selectedItem}
                  className="rounded-ctrl border border-red-200 bg-red-50/50 px-4 py-2 text-sm font-medium text-red-700 transition hover:border-red-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-400 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  删除
                </button>
              </div>

              <div className="space-y-3 rounded-ctrl border border-[var(--pp-border)] bg-[var(--pp-surface-2)]/40 p-3">
                <div className="pp-label text-ink-400">追加到当前条目</div>
                <textarea
                  value={appendText}
                  onChange={(event) => onAppendTextChange(event.target.value)}
                  className="min-h-[100px] w-full rounded-ctrl border border-[var(--pp-border)] bg-white/80 px-4 py-3 text-sm leading-6 text-ink-800 outline-none transition focus:border-[var(--pp-accent-border)] focus:ring-2 focus:ring-[var(--pp-accent-soft)]"
                  placeholder="在不覆盖原文的前提下，把新内容追加进当前条目。"
                />
                <button
                  type="button"
                  onClick={onAppend}
                  disabled={savePending || editorMode === 'create' || !selectedItem || !appendText.trim()}
                  className="rounded-ctrl border border-[var(--pp-border)] bg-[var(--pp-surface-2)] px-4 py-2 text-sm font-medium text-ink-600 transition hover:border-[var(--pp-accent-border)] hover:text-[var(--pp-accent)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--pp-accent-border)] disabled:cursor-not-allowed disabled:opacity-40"
                >
                  追加内容
                </button>
              </div>
            </div>
          </div>
        </div>
      ) : (
        <div className="px-5 py-4 text-sm text-ink-600">
          {message ? `${message} · ` : ''}当前汇总仍会继续自动带入生成请求。
        </div>
      )}
    </section>
  )
}



