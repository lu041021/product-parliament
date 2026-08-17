import { useCallback } from 'react'
import { getHistoryRecord } from '../api'
import type { HistoryRecordDetail } from '../types'
import { friendlyError } from '../statusText'

type UseHistoryRehydrationStateOptions = {
  setSelectedHistoryId: (id: string) => void
  setHistoryError: (msg: string) => void
  onApplyRecord: (record: HistoryRecordDetail) => void
}

export function useHistoryRehydrationState({
  setSelectedHistoryId,
  setHistoryError,
  onApplyRecord,
}: UseHistoryRehydrationStateOptions) {
  const refillFromHistory = useCallback(async (recordId: string) => {
    setHistoryError('')
    try {
      const record = await getHistoryRecord(recordId)
      setSelectedHistoryId(record.id)
      onApplyRecord(record)
    } catch (error) {
      setHistoryError(friendlyError(error))
    }
  }, [setSelectedHistoryId, setHistoryError, onApplyRecord])

  return { refillFromHistory }
}
