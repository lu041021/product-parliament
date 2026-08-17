import type { ProductMemoryCategory, ProductMemoryItemDetail, ProductMemoryScope } from './types'

export type MemoryDraft = {
  title: string
  category: ProductMemoryCategory
  content: string
  tagsText: string
  pinned: boolean
  scope: ProductMemoryScope
}

export const productMemoryCategoryLabelMap: Record<ProductMemoryCategory, string> = {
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

export function productMemoryCategoryLabel(category: ProductMemoryCategory): string {
  return productMemoryCategoryLabelMap[category] ?? category
}

export const emptyMemoryDraft = (): MemoryDraft => ({
  title: '',
  category: 'product_positioning',
  content: '',
  tagsText: '',
  pinned: false,
  scope: 'global',
})

export function memoryDraftFromItem(item: ProductMemoryItemDetail): MemoryDraft {
  return {
    title: item.title,
    category: item.category,
    content: item.content,
    tagsText: item.tags.join(', '),
    pinned: item.pinned,
    scope: item.scope,
  }
}

export function formatMemoryBulletList(items: string[], emptyText: string): string {
  return items.length ? items.map((item) => `- ${item}`).join('\n') : `- ${emptyText}`
}

export function parseTagsText(value: string): string[] {
  return value
    .split(/\r?\n|,/)
    .map((item) => item.trim())
    .filter(Boolean)
}

export function releaseReviewMemoryTitle(content: string): string {
  const normalized = content.trim().replace(/\s+/g, ' ')
  return normalized.slice(0, 24) || '复盘建议'
}
