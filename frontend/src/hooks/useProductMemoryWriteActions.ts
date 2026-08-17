import { useCallback, useState } from 'react'
import {
  checkMemoryConflicts,
  createProductMemoryItem,
  updateProductMemoryItem,
  appendToProductMemoryItem,
  markMemoryStale,
  deleteProductMemoryItem,
  mergeProductMemoryItems,
} from '../api'
import type { ProductMemoryCategory, ProductMemoryItemDetail, ProductMemoryItemSummary } from '../types'
import {
  type MemoryDraft,
  memoryDraftFromItem,
  productMemoryCategoryLabel,
  parseTagsText,
  releaseReviewMemoryTitle,
} from '../memoryHelpers'
import { friendlyError } from '../statusText'
import { memorySourceTypeLabel } from '../historyHelpers'
import type { MemoryEditorMode } from './useProductMemoryEditorState'

export type UseProductMemoryWriteActionsOptions = {
  currentProjectId: string | null
  selectedMemoryItemId: string | null
  selectedMemoryItem: ProductMemoryItemDetail | null
  memoryLookupItems: ProductMemoryItemSummary[]
  memoryEditorMode: MemoryEditorMode
  memoryDraft: MemoryDraft
  memoryAppendText: string
  setMemoryMessage: (value: string) => void
  clearMemoryMessage: () => void
  clearMemoryWriteError: () => void
  setMemoryWriteError: (value: string) => void
  showMemoryConflict: (warning: string, items: import('../types').MemoryConflictItem[]) => void
  clearMemoryConflict: () => void
  refreshMemory: () => Promise<void>
  selectMemoryItemAndSync: (itemId: string) => Promise<ProductMemoryItemDetail | null>
  updateSelectedMemoryItem: (item: ProductMemoryItemDetail) => void
  setMemoryAppendText: (value: string) => void
  setMemoryDraft: (draft: MemoryDraft) => void
  resetEditor: () => void
  loadHistory: () => void
}

export function useProductMemoryWriteActions({
  currentProjectId,
  selectedMemoryItemId,
  selectedMemoryItem,
  memoryLookupItems,
  memoryEditorMode,
  memoryDraft,
  memoryAppendText,
  setMemoryMessage,
  clearMemoryMessage,
  clearMemoryWriteError,
  setMemoryWriteError,
  showMemoryConflict,
  clearMemoryConflict,
  refreshMemory,
  selectMemoryItemAndSync,
  updateSelectedMemoryItem,
  setMemoryAppendText,
  setMemoryDraft,
  resetEditor,
  loadHistory,
}: UseProductMemoryWriteActionsOptions) {
  const [memorySavePending, setMemorySavePending] = useState(false)
  const [mergeSelectedIds, setMergeSelectedIds] = useState<string[]>([])
  const [mergeTitle, setMergeTitle] = useState('')
  const [mergeCategory, setMergeCategory] = useState<ProductMemoryCategory>('decision')

  const toggleMergeSelection = useCallback((itemId: string) => {
    setMergeSelectedIds((current) =>
      current.includes(itemId) ? current.filter((id) => id !== itemId) : [...current, itemId],
    )
  }, [])
  const handleMemorySave = useCallback(async (skipConflictCheck = false) => {
    if (!memoryDraft.content.trim()) {
      setMemoryWriteError('memory content is required')
      return
    }
    if (memoryEditorMode === 'create' && !skipConflictCheck) {
      try {
        const check = await checkMemoryConflicts({
          title: memoryDraft.title,
          category: memoryDraft.category,
          content: memoryDraft.content,
          tags: parseTagsText(memoryDraft.tagsText),
          source_record_id: '',
        })
        if (check.has_conflicts) {
          showMemoryConflict(check.message, check.conflicts)
          return
        }
      } catch {
        // 冲突检测失败不阻断保存
      }
    }
    clearMemoryConflict()
    setMemorySavePending(true)
    clearMemoryWriteError()
    try {
      if (memoryEditorMode === 'create') {
        const created = await createProductMemoryItem({
          title: memoryDraft.title,
          category: memoryDraft.category,
          content: memoryDraft.content,
          tags: parseTagsText(memoryDraft.tagsText),
          pinned: memoryDraft.pinned,
          scope: memoryDraft.scope,
          project_id: memoryDraft.scope === 'project' ? (currentProjectId || undefined) : undefined,
        })
        setMemoryMessage('Memory 条目已创建')
        await refreshMemory()
        await selectMemoryItemAndSync(created.id)
      } else if (selectedMemoryItemId) {
        const updated = await updateProductMemoryItem(selectedMemoryItemId, {
          title: memoryDraft.title,
          category: memoryDraft.category,
          content: memoryDraft.content,
          tags: parseTagsText(memoryDraft.tagsText),
          pinned: memoryDraft.pinned,
          status: selectedMemoryItem?.status,
          scope: memoryDraft.scope,
        })
        setMemoryMessage('Memory 条目已更新')
        await refreshMemory()
        updateSelectedMemoryItem(updated)
      }
      loadHistory()
    } catch (error) {
      setMemoryWriteError(friendlyError(error))
    } finally {
      setMemorySavePending(false)
    }
  }, [memoryDraft, memoryEditorMode, currentProjectId, selectedMemoryItemId, selectedMemoryItem,
    setMemoryWriteError, showMemoryConflict, clearMemoryConflict, setMemorySavePending,
    clearMemoryWriteError, setMemoryMessage, refreshMemory, selectMemoryItemAndSync,
    updateSelectedMemoryItem, loadHistory])

  const handleMemoryAppend = useCallback(async () => {
    if (!selectedMemoryItemId || !memoryAppendText.trim()) {
      return
    }
    setMemorySavePending(true)
    clearMemoryWriteError()
    try {
      const updated = await appendToProductMemoryItem(selectedMemoryItemId, {
        content: memoryAppendText,
        tags: parseTagsText(memoryDraft.tagsText),
        source_type: selectedMemoryItem?.source_type || 'manual',
        source_record_id: selectedMemoryItem?.source_record_id || '',
      })
      setMemoryMessage('内容已追加到当前 Memory 条目')
      setMemoryAppendText('')
      await refreshMemory()
      updateSelectedMemoryItem(updated)
      setMemoryDraft(memoryDraftFromItem(updated))
      loadHistory()
    } catch (error) {
      setMemoryWriteError(friendlyError(error))
    } finally {
      setMemorySavePending(false)
    }
  }, [selectedMemoryItemId, memoryAppendText, memoryDraft, selectedMemoryItem,
    setMemorySavePending, clearMemoryWriteError, setMemoryMessage, setMemoryAppendText,
    refreshMemory, updateSelectedMemoryItem, setMemoryDraft, loadHistory, setMemoryWriteError])

  const handleMemoryArchive = useCallback(async () => {
    if (!selectedMemoryItemId) return
    setMemorySavePending(true)
    clearMemoryWriteError()
    try {
      await updateProductMemoryItem(selectedMemoryItemId, { status: 'archived' })
      setMemoryMessage('Memory 条目已归档')
      await refreshMemory()
      resetEditor()
      loadHistory()
    } catch (error) {
      setMemoryWriteError(friendlyError(error))
    } finally {
      setMemorySavePending(false)
    }
  }, [selectedMemoryItemId, setMemorySavePending, clearMemoryWriteError, setMemoryMessage,
    refreshMemory, resetEditor, loadHistory, setMemoryWriteError])

  const handleMemoryMarkStale = useCallback(async () => {
    if (!selectedMemoryItemId) return
    setMemorySavePending(true)
    clearMemoryWriteError()
    try {
      await markMemoryStale(selectedMemoryItemId)
      setMemoryMessage('Memory 条目已标记为过期')
      await refreshMemory()
      loadHistory()
    } catch (error) {
      setMemoryWriteError(friendlyError(error))
    } finally {
      setMemorySavePending(false)
    }
  }, [selectedMemoryItemId, setMemorySavePending, clearMemoryWriteError, setMemoryMessage,
    refreshMemory, loadHistory, setMemoryWriteError])

  const handleMemoryDelete = useCallback(async () => {
    if (!selectedMemoryItemId) return
    setMemorySavePending(true)
    clearMemoryWriteError()
    try {
      await deleteProductMemoryItem(selectedMemoryItemId)
      setMemoryMessage('Memory 条目已删除')
      await refreshMemory()
      resetEditor()
      loadHistory()
    } catch (error) {
      setMemoryWriteError(friendlyError(error))
    } finally {
      setMemorySavePending(false)
    }
  }, [selectedMemoryItemId, setMemorySavePending, clearMemoryWriteError, setMemoryMessage,
    refreshMemory, resetEditor, loadHistory, setMemoryWriteError])

  const handleMemoryMerge = useCallback(async () => {
    if (mergeSelectedIds.length < 2) return
    setMemorySavePending(true)
    clearMemoryWriteError()
    try {
      const merged = await mergeProductMemoryItems({
        item_ids: mergeSelectedIds,
        title: mergeTitle,
        category: mergeCategory,
        tags: [],
      })
      setMemoryMessage('选中的 Memory 条目已合并')
      setMergeSelectedIds([])
      setMergeTitle('')
      setMergeCategory('decision')
      await refreshMemory()
      await selectMemoryItemAndSync(merged.id)
      loadHistory()
    } catch (error) {
      setMemoryWriteError(friendlyError(error))
    } finally {
      setMemorySavePending(false)
    }
  }, [mergeSelectedIds, mergeTitle, mergeCategory, setMemorySavePending, clearMemoryWriteError,
    setMemoryMessage, setMergeSelectedIds, setMergeTitle, setMergeCategory,
    refreshMemory, selectMemoryItemAndSync, loadHistory, setMemoryWriteError])

  const handleReleaseReviewMemoryAppend = useCallback(async (content: string, sourceRecordId: string) => {
    const suggestion = content.trim()
    if (!suggestion) {
      setMemoryWriteError('memory content is required')
      return
    }
    if (
      memoryLookupItems.some(
        (item) =>
          item.source_type === 'release_review' &&
          item.source_record_id === sourceRecordId &&
          item.summary.trim() === suggestion,
      )
    ) {
      setMemoryMessage('该复盘建议已经写入 Memory')
      return
    }
    setMemorySavePending(true)
    clearMemoryWriteError()
    clearMemoryMessage()
    try {
      const created = await createProductMemoryItem({
        title: releaseReviewMemoryTitle(suggestion),
        category: 'release_note',
        content: suggestion,
        tags: ['release_review'],
        source_type: 'release_review',
        source_record_id: sourceRecordId,
        pinned: false,
      })
      setMemoryMessage(
        `已把"${created.title}"写入 Product Memory / ${productMemoryCategoryLabel(created.category)}（来源：${memorySourceTypeLabel(
          created.source_type,
        )}）`,
      )
      await refreshMemory()
    } catch (error) {
      setMemoryWriteError(friendlyError(error))
    } finally {
      setMemorySavePending(false)
    }
  }, [memoryLookupItems, setMemoryWriteError, setMemoryMessage, setMemorySavePending,
    clearMemoryWriteError, clearMemoryMessage, refreshMemory])

  return {
    memorySavePending,
    setMemorySavePending,
    mergeSelectedIds,
    mergeTitle,
    mergeCategory,
    toggleMergeSelection,
    setMergeTitle,
    setMergeCategory,
    handleMemorySave,
    handleMemoryAppend,
    handleMemoryArchive,
    handleMemoryMarkStale,
    handleMemoryDelete,
    handleMemoryMerge,
    handleReleaseReviewMemoryAppend,
  }
}
