import { useCallback } from 'react'
import { addHistoryToProductMemory } from '../api'
import type { HistoryRecordSummary, ProductMemoryItemDetail } from '../types'
import { categoryForHistoryRecord, memorySourceTypeLabel } from '../historyHelpers'
import { productMemoryCategoryLabel } from '../memoryHelpers'
import { friendlyError } from '../statusText'

type UseHistoryMemoryActionsOptions = {
  historyItems: HistoryRecordSummary[]
  setMemorySavePending: (pending: boolean) => void
  setMemoryMessage: (value: string) => void
  clearMemoryMessage: () => void
  setMemoryWriteError: (value: string) => void
  clearMemoryWriteError: () => void
  setHistoryError: (value: string) => void
  refreshMemory: () => Promise<void>
  selectMemoryItemAndSync: (itemId: string) => Promise<ProductMemoryItemDetail | null>
  loadHistory: () => void
}

export function useHistoryMemoryActions({
  historyItems,
  setMemorySavePending,
  setMemoryMessage,
  clearMemoryMessage,
  setMemoryWriteError,
  clearMemoryWriteError,
  setHistoryError,
  refreshMemory,
  selectMemoryItemAndSync,
  loadHistory,
}: UseHistoryMemoryActionsOptions) {
  const appendHistoryToMemory = useCallback(async (recordId: string) => {
    const historyItem = historyItems.find((item) => item.id === recordId)
    setMemorySavePending(true)
    clearMemoryWriteError()
    clearMemoryMessage()
    try {
      const created = await addHistoryToProductMemory({
        history_record_id: recordId,
        category: historyItem ? categoryForHistoryRecord(historyItem) : undefined,
      })
      setMemoryMessage(
        `已把”${created.title}”沉淀到 Product Memory / ${productMemoryCategoryLabel(created.category)}（来源：${memorySourceTypeLabel(
          historyItem?.type ?? created.source_type,
        )}）`,
      )
      await refreshMemory()
      await selectMemoryItemAndSync(created.id)
      void loadHistory()
    } catch (error) {
      setMemoryWriteError(friendlyError(error))
      setHistoryError(friendlyError(error))
    } finally {
      setMemorySavePending(false)
    }
  }, [historyItems, setMemorySavePending, clearMemoryWriteError, clearMemoryMessage, setMemoryMessage, refreshMemory, selectMemoryItemAndSync, loadHistory, setMemoryWriteError, setHistoryError])

  return {
    appendHistoryToMemory,
  }
}
