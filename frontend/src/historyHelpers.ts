import type {
  HistoryRecordDetail,
  HistoryRecordSummary,
  HistoryRecordType,
  HistoryMemoryStatus,
  ProductMemoryCategory,
  ProductMemoryItemSummary,
  ProductMemoryItemDetail,
} from './types'
import type { MemoryLookupState } from './hooks/useProductMemoryListState'
import { productMemoryCategoryLabel } from './memoryHelpers'

export type HistoryEnvelope<TRequest, TResponse> = {
  request?: TRequest
  response?: TResponse
}

export function mergeHistoryItems(
  current: HistoryRecordSummary[],
  incoming: HistoryRecordSummary[],
): HistoryRecordSummary[] {
  const seen = new Set(current.map((item) => item.id))
  const merged = [...current]
  for (const item of incoming) {
    if (!seen.has(item.id)) {
      seen.add(item.id)
      merged.push(item)
    }
  }
  return merged
}

export function historyRecordTypeLabel(recordType: HistoryRecordType): string {
  switch (recordType) {
    case 'idea':
      return '想法 / PRD'
    case 'idea_asset':
      return '想法资产'
    case 'task':
      return '任务'
    case 'coding_prompt':
      return '编码提示词'
    case 'review':
      return '代码审查'
    case 'test_checklist':
      return '测试清单'
    case 'release_review':
      return '版本复盘'
    case 'tech_plan':
      return '技术方案'
    case 'product_memory':
      return '产品记忆'
    case 'product_decision':
      return '产品决策'
  }
}

export function memorySourceTypeLabel(sourceType: string): string {
  switch (sourceType) {
    case 'manual':
      return '手动创建'
    case 'merged':
      return '合并条目'
    case 'history':
      return '历史沉淀'
    case 'idea':
    case 'idea_asset':
    case 'task':
    case 'coding_prompt':
    case 'review':
    case 'test_checklist':
    case 'release_review':
    case 'tech_plan':
    case 'product_memory':
    case 'product_decision':
      return historyRecordTypeLabel(sourceType)
    default:
      return sourceType || '未知来源'
  }
}

export function extractHistoryEnvelope<TRequest, TResponse>(
  record: HistoryRecordDetail,
): HistoryEnvelope<TRequest, TResponse> {
  const envelope = (record.structured_data as HistoryEnvelope<TRequest, TResponse>) || {}
  const response = envelope.response
  const memoryUsage = (record.structured_data as { memory_usage?: { used_memory_ids?: string[]; omissions?: unknown[] } })
    .memory_usage
  if (!response || typeof response !== 'object') {
    return envelope
  }
  return {
    ...envelope,
    response: {
      ...(response as Record<string, unknown>),
      history_record_id: (response as Record<string, unknown>).history_record_id ?? record.id,
      used_memory_ids: (response as Record<string, unknown>).used_memory_ids
        ?? memoryUsage?.used_memory_ids
        ?? [],
      memory_omissions: (response as Record<string, unknown>).memory_omissions
        ?? memoryUsage?.omissions
        ?? [],
    } as TResponse,
  }
}

export function categoryForHistoryRecord(record: HistoryRecordSummary): ProductMemoryCategory {
  if (record.type === 'product_decision') {
    return 'decision'
  }
  if (record.type === 'release_review') {
    return 'release_note'
  }
  if (record.type === 'task' || record.type === 'test_checklist') {
    return 'todo'
  }
  return 'product_positioning'
}

export function linkedMemoryItemsForRecord(
  record: HistoryRecordSummary,
  memoryItems: ProductMemoryItemSummary[],
): ProductMemoryItemSummary[] {
  return memoryItems.filter(
    (memoryItem) => memoryItem.source_type === record.type && memoryItem.source_record_id === record.id,
  )
}

export function historyMemoryStatusForRecord(
  record: HistoryRecordSummary,
  memoryItems: ProductMemoryItemSummary[],
  lookupState: MemoryLookupState,
): HistoryMemoryStatus | null {
  if (record.type === 'idea_asset' || record.type === 'tech_plan') {
    return null
  }

  if (record.type === 'product_memory') {
    return '已沉淀'
  }

  if (lookupState === 'error') {
    return '沉淀状态待刷新'
  }

  if (lookupState !== 'success') {
    return null
  }

  const linked = memoryItems.some(
    (memoryItem) => memoryItem.source_type === record.type && memoryItem.source_record_id === record.id,
  )
  return linked ? '已沉淀' : '可沉淀'
}

export function historyMemoryRelationForRecord(
  record: HistoryRecordSummary,
  memoryItems: ProductMemoryItemSummary[],
  lookupState: MemoryLookupState,
): string {
  if (
    record.type === 'product_memory' ||
    record.type === 'idea_asset' ||
    record.type === 'tech_plan' ||
    lookupState !== 'success'
  ) {
    return ''
  }

  const categories = Array.from(
    new Set(
      linkedMemoryItemsForRecord(record, memoryItems).map((memoryItem) =>
        productMemoryCategoryLabel(memoryItem.category),
      ),
    ),
  )

  return categories.length ? `已沉淀到：${categories.join('、')}` : ''
}

export function resolveReleaseReviewSourceRecordId(featureName: string, historyRecordId?: string): string {
  return historyRecordId?.trim() || featureName.trim() || 'release-review'
}

export function productMemorySourceSummary(
  item: ProductMemoryItemDetail,
  historyTitleById: Record<string, string>,
): string {
  const sourceLabel = memorySourceTypeLabel(item.source_type)

  if (item.source_type === 'merged' && item.merged_from_ids.length) {
    return `来源：${sourceLabel} · ${item.merged_from_ids.length} 个 Memory 条目`
  }

  if (item.source_record_id) {
    return `来源：${sourceLabel} · ${historyTitleById[item.source_record_id] || item.source_record_id}`
  }

  return `来源：${sourceLabel}`
}
