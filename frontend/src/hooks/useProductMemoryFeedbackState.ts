import { useCallback, useState } from 'react'
import type { MemoryConflictItem } from '../types'

export type UseProductMemoryFeedbackStateReturn = {
  memoryMessage: string
  memoryWriteError: string
  conflictWarning: string
  conflictItems: MemoryConflictItem[]
  setMemoryMessage: (value: string) => void
  clearMemoryMessage: () => void
  setMemoryWriteError: (value: string) => void
  clearMemoryWriteError: () => void
  showMemoryConflict: (warning: string, items: MemoryConflictItem[]) => void
  clearMemoryConflict: () => void
}

export function useProductMemoryFeedbackState(): UseProductMemoryFeedbackStateReturn {
  const [memoryMessage, setMemoryMessage] = useState('')
  const [memoryWriteError, setMemoryWriteError] = useState('')
  const [conflictWarning, setConflictWarning] = useState('')
  const [conflictItems, setConflictItems] = useState<MemoryConflictItem[]>([])

  const clearMemoryMessage = useCallback(() => setMemoryMessage(''), [])
  const clearMemoryWriteError = useCallback(() => setMemoryWriteError(''), [])

  const showMemoryConflict = useCallback((warning: string, items: MemoryConflictItem[]) => {
    setConflictWarning(warning)
    setConflictItems(items)
  }, [])

  const clearMemoryConflict = useCallback(() => {
    setConflictWarning('')
    setConflictItems([])
  }, [])

  return {
    memoryMessage,
    memoryWriteError,
    conflictWarning,
    conflictItems,
    setMemoryMessage,
    clearMemoryMessage,
    setMemoryWriteError,
    clearMemoryWriteError,
    showMemoryConflict,
    clearMemoryConflict,
  }
}
