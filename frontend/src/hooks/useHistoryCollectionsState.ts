import { useCallback, useEffect, useRef, useState } from 'react'
import { listHistoryRecords } from '../api'
import type { HistoryRecordSummary, TaskRecordStatus } from '../types'
import { mergeHistoryItems } from '../historyHelpers'
import { friendlyError } from '../statusText'

export type TaskStatusFilter = TaskRecordStatus | ''

type HistoryStatus = 'idle' | 'loading' | 'success' | 'error'

const HISTORY_PAGE_SIZE = 20
const IDEA_ASSET_QUERY_LIMIT = 100
const TASK_QUERY_LIMIT = 100

type UseHistoryCollectionsStateOptions = {
  currentProjectId: string | null
  taskStatusFilter: TaskStatusFilter
  onIdeaLoadError?: (error: string) => void
}

export function useHistoryCollectionsState({
  currentProjectId,
  taskStatusFilter,
  onIdeaLoadError,
}: UseHistoryCollectionsStateOptions) {
  const [historyItems, setHistoryItems] = useState<HistoryRecordSummary[]>([])
  const [historyStatus, setHistoryStatus] = useState<HistoryStatus>('idle')
  const [historyError, setHistoryError] = useState('')
  const [historyTotal, setHistoryTotal] = useState(0)
  const [historyHasMore, setHistoryHasMore] = useState(false)
  const [historyLoadingMore, setHistoryLoadingMore] = useState(false)
  const [ideaAssetItems, setIdeaAssetItems] = useState<HistoryRecordSummary[]>([])
  const [taskItems, setTaskItems] = useState<HistoryRecordSummary[]>([])
  const historyRequestIdRef = useRef(0)
  const ideaRequestIdRef = useRef(0)
  const taskRequestIdRef = useRef(0)

  const loadHistory = useCallback(async () => {
    const requestId = ++historyRequestIdRef.current
    setHistoryStatus('loading')
    setHistoryError('')
    setHistoryLoadingMore(false)
    try {
      const response = await listHistoryRecords({
        limit: HISTORY_PAGE_SIZE,
        offset: 0,
        project_id: currentProjectId || undefined,
      })
      if (requestId !== historyRequestIdRef.current) {
        return
      }
      setHistoryItems(response.items)
      setHistoryTotal(response.total)
      setHistoryHasMore(response.has_more)
      setHistoryStatus('success')
    } catch (error) {
      if (requestId === historyRequestIdRef.current) {
        setHistoryStatus('error')
        setHistoryError(friendlyError(error))
      }
    }
  }, [currentProjectId])

  const loadMoreHistory = useCallback(async () => {
    if (historyLoadingMore || !historyHasMore) {
      return
    }
    const requestId = ++historyRequestIdRef.current
    setHistoryLoadingMore(true)
    setHistoryError('')
    try {
      const response = await listHistoryRecords({
        limit: HISTORY_PAGE_SIZE,
        offset: historyItems.length,
        project_id: currentProjectId || undefined,
      })
      if (requestId !== historyRequestIdRef.current) {
        return
      }
      setHistoryItems((current) => mergeHistoryItems(current, response.items))
      setHistoryTotal(response.total)
      setHistoryHasMore(response.has_more)
    } catch (error) {
      if (requestId === historyRequestIdRef.current) {
        setHistoryError(friendlyError(error))
      }
    } finally {
      if (requestId === historyRequestIdRef.current) {
        setHistoryLoadingMore(false)
      }
    }
  }, [currentProjectId, historyHasMore, historyItems.length, historyLoadingMore])

  const loadIdeaAssets = useCallback(async () => {
    const requestId = ++ideaRequestIdRef.current
    try {
      const response = await listHistoryRecords({
        type: 'idea_asset',
        limit: IDEA_ASSET_QUERY_LIMIT,
        offset: 0,
        project_id: currentProjectId || undefined,
      })
      if (requestId === ideaRequestIdRef.current) {
        setIdeaAssetItems(response.items)
      }
    } catch (error) {
      if (requestId === ideaRequestIdRef.current) {
        onIdeaLoadError?.(friendlyError(error))
      }
    }
  }, [currentProjectId, onIdeaLoadError])

  const loadTaskRecords = useCallback(async () => {
    const requestId = ++taskRequestIdRef.current
    try {
      const response = await listHistoryRecords({
        type: 'task',
        status: taskStatusFilter || undefined,
        limit: TASK_QUERY_LIMIT,
        offset: 0,
        project_id: currentProjectId || undefined,
      })
      if (requestId === taskRequestIdRef.current) {
        setTaskItems(response.items)
      }
    } catch (error) {
      if (requestId === taskRequestIdRef.current) {
        setHistoryError(friendlyError(error))
      }
    }
  }, [currentProjectId, taskStatusFilter])

  useEffect(() => () => {
    historyRequestIdRef.current += 1
    ideaRequestIdRef.current += 1
    taskRequestIdRef.current += 1
  }, [])

  // mount: initial load
  useEffect(() => {
    void loadHistory()
    void loadIdeaAssets()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // project switch: reload all collections
  useEffect(() => {
    void loadHistory()
    void loadIdeaAssets()
    void loadTaskRecords()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentProjectId])

  // task filter change: reload task list only
  useEffect(() => {
    void loadTaskRecords()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [taskStatusFilter])

  return {
    historyItems,
    historyStatus,
    historyError,
    historyTotal,
    historyHasMore,
    historyLoadingMore,
    ideaAssetItems,
    taskItems,
    setHistoryItems,
    setHistoryError,
    setIdeaAssetItems,
    setTaskItems,
    loadHistory,
    loadMoreHistory,
    loadIdeaAssets,
    loadTaskRecords,
  }
}
