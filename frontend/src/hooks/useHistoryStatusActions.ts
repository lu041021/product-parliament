import { useCallback, useState } from 'react'
import type { Dispatch, SetStateAction } from 'react'
import { updateTaskHistoryStatus, updateIdeaAssetStatus as apiUpdateIdeaAssetStatus } from '../api'
import type { HistoryRecordDetail, HistoryRecordSummary, IdeaAssetStatus, TaskRecordStatus } from '../types'
import type { TaskStatusFilter } from './useHistoryCollectionsState'
import { friendlyError } from '../statusText'

function ideaAssetStatusLabel(status: IdeaAssetStatus): string {
  switch (status) {
    case 'inbox': return 'Inbox'
    case 'reviewing': return 'Reviewing'
    case 'ready': return 'Ready'
    case 'parked': return 'Parked'
  }
}

type UseHistoryStatusActionsOptions = {
  taskStatusFilter: TaskStatusFilter
  selectedTaskId: string | null
  selectedIdeaId: string | null
  setHistoryError: (msg: string) => void
  setIdeaError: (msg: string) => void
  setIdeaMessage: (msg: string) => void
  setHistoryItems: Dispatch<SetStateAction<HistoryRecordSummary[]>>
  setTaskItems: Dispatch<SetStateAction<HistoryRecordSummary[]>>
  setIdeaAssetItems: Dispatch<SetStateAction<HistoryRecordSummary[]>>
  setSelectedTaskDetail: (detail: HistoryRecordDetail | null) => void
  setSelectedIdeaId: (id: string | null) => void
  setSelectedIdeaDetail: (detail: HistoryRecordDetail | null) => void
  loadHistory: () => void
  loadIdeaAssets: () => void
}

export function useHistoryStatusActions({
  taskStatusFilter,
  selectedTaskId,
  selectedIdeaId,
  setHistoryError,
  setIdeaError,
  setIdeaMessage,
  setHistoryItems,
  setTaskItems,
  setIdeaAssetItems,
  setSelectedTaskDetail,
  setSelectedIdeaId,
  setSelectedIdeaDetail,
  loadHistory,
  loadIdeaAssets,
}: UseHistoryStatusActionsOptions) {
  const [statusPendingId, setStatusPendingId] = useState<string | null>(null)
  const [ideaStatusPendingId, setIdeaStatusPendingId] = useState<string | null>(null)

  const updateTaskStatus = useCallback(async (recordId: string, status: TaskRecordStatus) => {
    setStatusPendingId(recordId)
    setHistoryError('')
    try {
      const updated = await updateTaskHistoryStatus(recordId, { status })
      setHistoryItems((current) =>
        current.map((item) =>
          item.id === recordId ? { ...item, status: updated.status, updated_at: updated.updated_at } : item,
        ),
      )
      setTaskItems((current) =>
        current
          .map((item) =>
            item.id === recordId ? { ...item, status: updated.status, updated_at: updated.updated_at } : item,
          )
          .filter((item) => !taskStatusFilter || item.status === taskStatusFilter),
      )
      if (selectedTaskId === recordId) {
        setSelectedTaskDetail(updated)
      }
      void loadHistory()
    } catch (error) {
      setHistoryError(friendlyError(error))
    } finally {
      setStatusPendingId(null)
    }
  }, [taskStatusFilter, selectedTaskId, setHistoryError, setHistoryItems, setTaskItems, setSelectedTaskDetail, loadHistory])

  const updateIdeaAssetStatus = useCallback(async (recordId: string, status: IdeaAssetStatus) => {
    setIdeaStatusPendingId(recordId)
    setIdeaError('')
    try {
      const updated = await apiUpdateIdeaAssetStatus(recordId, { status })
      const applyStatus = (item: HistoryRecordSummary) =>
        item.id === recordId
          ? { ...item, status: updated.status, updated_at: updated.updated_at }
          : item
      setHistoryItems((current) => current.map(applyStatus))
      setIdeaAssetItems((current) => current.map(applyStatus))
      if (status === 'parked') {
        if (selectedIdeaId === recordId) {
          setSelectedIdeaId(null)
          setSelectedIdeaDetail(null)
        }
        setIdeaMessage(`已归档“${updated.title}”，可在历史记录中找回。`)
      } else {
        if (selectedIdeaId === recordId) {
          setSelectedIdeaDetail(updated)
        }
        setIdeaMessage(`已把“${updated.title}”标记为 ${ideaAssetStatusLabel(updated.status as IdeaAssetStatus)}`)
      }
      void loadHistory()
      void loadIdeaAssets()
    } catch (error) {
      setIdeaError(friendlyError(error))
    } finally {
      setIdeaStatusPendingId(null)
    }
  }, [selectedIdeaId, setIdeaError, setIdeaMessage, setHistoryItems, setIdeaAssetItems,
    setSelectedIdeaId, setSelectedIdeaDetail, loadHistory, loadIdeaAssets])

  return {
    statusPendingId,
    ideaStatusPendingId,
    updateTaskStatus,
    updateIdeaAssetStatus,
  }
}
