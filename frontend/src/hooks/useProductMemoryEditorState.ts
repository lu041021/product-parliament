import { useCallback, useState, type Dispatch, type SetStateAction } from 'react'
import type { ProductMemoryItemDetail } from '../types'
import { type MemoryDraft, emptyMemoryDraft, memoryDraftFromItem } from '../memoryHelpers'

export type MemoryEditorMode = 'create' | 'edit'

export type UseProductMemoryEditorStateReturn = {
  memoryEditorMode: MemoryEditorMode
  memoryDraft: MemoryDraft
  memoryAppendText: string
  setMemoryDraft: Dispatch<SetStateAction<MemoryDraft>>
  setMemoryAppendText: Dispatch<SetStateAction<string>>
  resetMemoryEditor: () => void
  enterCreateMode: (draft?: MemoryDraft) => void
  enterEditModeFromItem: (item: ProductMemoryItemDetail) => void
}

export function useProductMemoryEditorState(): UseProductMemoryEditorStateReturn {
  const [memoryEditorMode, setMemoryEditorMode] = useState<MemoryEditorMode>('create')
  const [memoryDraft, setMemoryDraft] = useState<MemoryDraft>(emptyMemoryDraft)
  const [memoryAppendText, setMemoryAppendText] = useState('')

  const resetMemoryEditor = useCallback(() => {
    setMemoryEditorMode('create')
    setMemoryDraft(emptyMemoryDraft())
    setMemoryAppendText('')
  }, [])

  const enterCreateMode = useCallback((draft?: MemoryDraft) => {
    setMemoryEditorMode('create')
    setMemoryDraft(draft ?? emptyMemoryDraft())
    setMemoryAppendText('')
  }, [])

  const enterEditModeFromItem = useCallback((item: ProductMemoryItemDetail) => {
    setMemoryEditorMode('edit')
    setMemoryDraft(memoryDraftFromItem(item))
    setMemoryAppendText('')
  }, [])

  return {
    memoryEditorMode,
    memoryDraft,
    memoryAppendText,
    setMemoryDraft,
    setMemoryAppendText,
    resetMemoryEditor,
    enterCreateMode,
    enterEditModeFromItem,
  }
}
