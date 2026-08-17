import { useCallback, useEffect, useRef, useState } from 'react'
import { listProductMemory, getProductMemoryItem } from '../api'
import type { ProductMemoryFilters } from '../api'
import type { ProductMemoryItemDetail, ProductMemoryItemSummary } from '../types'
import { saveProductMemory } from '../storage'
import { friendlyError } from '../statusText'

export type MemoryLookupState = 'idle' | 'success' | 'error'

export type UseProductMemoryListStateOptions = {
  currentProjectId: string | null
  fallbackMemory: string
  onSelectionInvalidated?: () => void
}

export type UseProductMemoryListStateReturn = {
  memoryContext: string
  memoryLoading: boolean
  memoryError: string
  memoryHasLoaded: boolean
  memoryItems: ProductMemoryItemSummary[]
  memoryLookupItems: ProductMemoryItemSummary[]
  memoryLookupState: MemoryLookupState
  memoryFilters: ProductMemoryFilters
  selectedMemoryItemId: string | null
  selectedMemoryItem: ProductMemoryItemDetail | null
  setMemoryContext: (value: string) => void
  setMemoryFilter: (key: keyof ProductMemoryFilters, value: string) => void
  clearSelectedMemoryItem: () => void
  refreshMemory: () => Promise<void>
  selectMemoryItem: (itemId: string) => Promise<ProductMemoryItemDetail | null>
  updateSelectedMemoryItem: (item: ProductMemoryItemDetail) => void
}

export function useProductMemoryListState({
  currentProjectId,
  fallbackMemory,
  onSelectionInvalidated,
}: UseProductMemoryListStateOptions): UseProductMemoryListStateReturn {
  const [memoryContext, setMemoryContext] = useState(fallbackMemory)
  const [memoryLoading, setMemoryLoading] = useState(false)
  const [memoryError, setMemoryError] = useState('')
  const [memoryHasLoaded, setMemoryHasLoaded] = useState(false)
  const [memoryItems, setMemoryItems] = useState<ProductMemoryItemSummary[]>([])
  const [memoryLookupItems, setMemoryLookupItems] = useState<ProductMemoryItemSummary[]>([])
  const [memoryLookupState, setMemoryLookupState] = useState<MemoryLookupState>('idle')
  const [memoryFilters, setMemoryFilters] = useState<ProductMemoryFilters>({
    category: '',
    status: 'active',
    pinned: 'all',
    tag: '',
  })
  const [selectedMemoryItemId, setSelectedMemoryItemId] = useState<string | null>(null)
  const [selectedMemoryItem, setSelectedMemoryItem] = useState<ProductMemoryItemDetail | null>(null)

  // Keep stable ref to avoid stale closures in refreshMemory
  const memoryHasLoadedRef = useRef(memoryHasLoaded)
  memoryHasLoadedRef.current = memoryHasLoaded
  const selectedMemoryItemIdRef = useRef(selectedMemoryItemId)
  selectedMemoryItemIdRef.current = selectedMemoryItemId
  const onSelectionInvalidatedRef = useRef(onSelectionInvalidated)
  onSelectionInvalidatedRef.current = onSelectionInvalidated
  const memoryRequestIdRef = useRef(0)
  const selectionRequestIdRef = useRef(0)

  const refreshMemory = useCallback(async () => {
    const requestId = ++memoryRequestIdRef.current
    setMemoryLoading(true)
    setMemoryError('')
    try {
      const projectFilter = currentProjectId ? { project_id: currentProjectId } : {}
      const [visibleResult, lookupResult] = await Promise.allSettled([
        listProductMemory({ ...memoryFilters, ...projectFilter }),
        listProductMemory({ status: '', ...projectFilter }),
      ])

      if (requestId !== memoryRequestIdRef.current) {
        return
      }

      if (lookupResult.status === 'fulfilled') {
        setMemoryLookupItems(lookupResult.value.items)
        setMemoryLookupState('success')
      } else {
        setMemoryLookupItems([])
        setMemoryLookupState('error')
      }

      if (visibleResult.status !== 'fulfilled') {
        throw visibleResult.reason
      }

      const response = visibleResult.value
      setMemoryItems(response.items)
      setMemoryContext(
        response.context_markdown.trim()
          ? response.context_markdown
          : memoryHasLoadedRef.current
            ? ''
            : fallbackMemory,
      )
      setMemoryHasLoaded(true)

      if (selectedMemoryItemIdRef.current && !response.items.some((item) => item.id === selectedMemoryItemIdRef.current)) {
        setSelectedMemoryItemId(null)
        setSelectedMemoryItem(null)
        onSelectionInvalidatedRef.current?.()
      }
    } catch (error) {
      if (requestId === memoryRequestIdRef.current) {
        setMemoryError(friendlyError(error))
      }
    } finally {
      if (requestId === memoryRequestIdRef.current) {
        setMemoryLoading(false)
      }
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentProjectId, memoryFilters, fallbackMemory])

  const selectMemoryItem = useCallback(async (itemId: string): Promise<ProductMemoryItemDetail | null> => {
    const requestId = ++selectionRequestIdRef.current
    setMemoryError('')
    try {
      const item = await getProductMemoryItem(itemId)
      if (requestId !== selectionRequestIdRef.current) {
        return null
      }
      setSelectedMemoryItemId(item.id)
      setSelectedMemoryItem(item)
      return item
    } catch (error) {
      if (requestId === selectionRequestIdRef.current) {
        setMemoryError(friendlyError(error))
      }
      return null
    }
  }, [])

  const setMemoryFilter = useCallback((key: keyof ProductMemoryFilters, value: string) => {
    setMemoryFilters((prev) => ({ ...prev, [key]: value }))
  }, [])

  const clearSelectedMemoryItem = useCallback(() => {
    selectionRequestIdRef.current += 1
    setSelectedMemoryItemId(null)
    setSelectedMemoryItem(null)
  }, [])

  const updateSelectedMemoryItem = useCallback((item: ProductMemoryItemDetail) => {
    setSelectedMemoryItem(item)
  }, [])

  // Persist aggregate memory context
  useEffect(() => {
    saveProductMemory(memoryContext)
  }, [memoryContext])

  useEffect(() => () => {
    memoryRequestIdRef.current += 1
    selectionRequestIdRef.current += 1
  }, [])

  // Reload when project switches
  useEffect(() => {
    void refreshMemory()
  // Only trigger on project change; refreshMemory is stable per project+filters
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentProjectId])

  // Reload when filters change
  useEffect(() => {
    void refreshMemory()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [memoryFilters.category, memoryFilters.status, memoryFilters.pinned, memoryFilters.tag])

  return {
    memoryContext,
    memoryLoading,
    memoryError,
    memoryHasLoaded,
    memoryItems,
    memoryLookupItems,
    memoryLookupState,
    memoryFilters,
    selectedMemoryItemId,
    selectedMemoryItem,
    setMemoryContext,
    setMemoryFilter,
    clearSelectedMemoryItem,
    refreshMemory,
    selectMemoryItem,
    updateSelectedMemoryItem,
  }
}
