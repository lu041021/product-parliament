import { useCallback, useEffect, useRef, useState } from 'react'
import { getHistoryRecord } from '../api'
import type { HistoryRecordDetail, HistoryRecordSummary } from '../types'
import { friendlyError } from '../statusText'

type UseHistorySelectionStateOptions = {
  ideaItems: HistoryRecordSummary[]
  taskItems: HistoryRecordSummary[]
}

export function useHistorySelectionState({ ideaItems, taskItems }: UseHistorySelectionStateOptions) {
  const [selectedHistoryId, setSelectedHistoryId] = useState<string | null>(null)
  const [selectedIdeaId, setSelectedIdeaIdState] = useState<string | null>(null)
  const [selectedIdeaDetail, setSelectedIdeaDetail] = useState<HistoryRecordDetail | null>(null)
  const [ideaDetailLoading, setIdeaDetailLoading] = useState(false)
  const [ideaDetailError, setIdeaDetailError] = useState('')
  const [selectedTaskId, setSelectedTaskIdState] = useState<string | null>(null)
  const [selectedTaskDetail, setSelectedTaskDetail] = useState<HistoryRecordDetail | null>(null)
  const [taskDetailLoading, setTaskDetailLoading] = useState(false)
  const [taskDetailError, setTaskDetailError] = useState('')
  const ideaRequestIdRef = useRef(0)
  const taskRequestIdRef = useRef(0)

  const setSelectedIdeaId = useCallback((recordId: string | null) => {
    ideaRequestIdRef.current += 1
    setSelectedIdeaIdState(recordId)
    setIdeaDetailLoading(false)
  }, [])

  const setSelectedTaskId = useCallback((recordId: string | null) => {
    taskRequestIdRef.current += 1
    setSelectedTaskIdState(recordId)
    setTaskDetailLoading(false)
  }, [])

  const loadIdeaDetail = useCallback(async (recordId: string): Promise<HistoryRecordDetail | null> => {
    const requestId = ++ideaRequestIdRef.current
    setIdeaDetailLoading(true)
    setIdeaDetailError('')
    try {
      const record = await getHistoryRecord(recordId)
      if (record.type !== 'idea_asset') {
        throw new Error('selected record is not an idea asset')
      }
      if (requestId !== ideaRequestIdRef.current) {
        return null
      }
      setSelectedIdeaDetail(record)
      return record
    } catch (error) {
      if (requestId === ideaRequestIdRef.current) {
        setSelectedIdeaDetail(null)
        setIdeaDetailError(friendlyError(error))
      }
      return null
    } finally {
      if (requestId === ideaRequestIdRef.current) {
        setIdeaDetailLoading(false)
      }
    }
  }, [])

  const loadTaskDetail = useCallback(async (recordId: string): Promise<void> => {
    const requestId = ++taskRequestIdRef.current
    setTaskDetailLoading(true)
    setTaskDetailError('')
    try {
      const record = await getHistoryRecord(recordId)
      if (record.type !== 'task') {
        throw new Error('selected record is not a task')
      }
      if (requestId !== taskRequestIdRef.current) {
        return
      }
      setSelectedTaskDetail(record)
    } catch (error) {
      if (requestId === taskRequestIdRef.current) {
        setSelectedTaskDetail(null)
        setTaskDetailError(friendlyError(error))
      }
    } finally {
      if (requestId === taskRequestIdRef.current) {
        setTaskDetailLoading(false)
      }
    }
  }, [])

  const selectIdea = useCallback((recordId: string) => {
    setSelectedIdeaId(recordId)
    void loadIdeaDetail(recordId)
  }, [loadIdeaDetail])

  const selectTask = useCallback((recordId: string) => {
    setSelectedTaskId(recordId)
    void loadTaskDetail(recordId)
  }, [loadTaskDetail])

  // auto-select first idea when list changes
  useEffect(() => {
    if (!ideaItems.length) {
      if (selectedIdeaId !== null) {
        setSelectedIdeaId(null)
        setSelectedIdeaDetail(null)
        setIdeaDetailError('')
      }
      return
    }
    if (!selectedIdeaId || !ideaItems.some((item) => item.id === selectedIdeaId)) {
      const nextIdeaId = ideaItems[0].id
      setSelectedIdeaId(nextIdeaId)
      void loadIdeaDetail(nextIdeaId)
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ideaItems, selectedIdeaId])

  // auto-select first task when list changes
  useEffect(() => {
    if (!taskItems.length) {
      if (selectedTaskId !== null) {
        setSelectedTaskId(null)
        setSelectedTaskDetail(null)
        setTaskDetailError('')
      }
      return
    }
    if (!selectedTaskId || !taskItems.some((item) => item.id === selectedTaskId)) {
      const nextTaskId = taskItems[0].id
      setSelectedTaskId(nextTaskId)
      void loadTaskDetail(nextTaskId)
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [taskItems, selectedTaskId])

  useEffect(() => () => {
    ideaRequestIdRef.current += 1
    taskRequestIdRef.current += 1
  }, [])

  return {
    selectedHistoryId,
    setSelectedHistoryId,
    selectedIdeaId,
    setSelectedIdeaId,
    selectedIdeaDetail,
    setSelectedIdeaDetail,
    ideaDetailLoading,
    ideaDetailError,
    setIdeaDetailError,
    selectedTaskId,
    setSelectedTaskId,
    selectedTaskDetail,
    setSelectedTaskDetail,
    taskDetailLoading,
    taskDetailError,
    loadIdeaDetail,
    loadTaskDetail,
    selectIdea,
    selectTask,
  }
}
