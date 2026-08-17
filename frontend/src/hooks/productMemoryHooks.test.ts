import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { emptyMemoryDraft } from '../memoryHelpers'
import type { MemoryConflictItem, ProductMemoryItemDetail, ProductMemoryItemSummary } from '../types'
import { useProductMemoryEditorState } from './useProductMemoryEditorState'
import { useProductMemoryFeedbackState } from './useProductMemoryFeedbackState'
import { useProductMemoryListState } from './useProductMemoryListState'
import {
  type UseProductMemoryWriteActionsOptions,
  useProductMemoryWriteActions,
} from './useProductMemoryWriteActions'

const apiMocks = vi.hoisted(() => ({
  listProductMemory: vi.fn(),
  getProductMemoryItem: vi.fn(),
  checkMemoryConflicts: vi.fn(),
  createProductMemoryItem: vi.fn(),
  updateProductMemoryItem: vi.fn(),
  appendToProductMemoryItem: vi.fn(),
  markMemoryStale: vi.fn(),
  deleteProductMemoryItem: vi.fn(),
  mergeProductMemoryItems: vi.fn(),
}))

const storageMocks = vi.hoisted(() => ({ saveProductMemory: vi.fn() }))

vi.mock('../api', () => apiMocks)
vi.mock('../storage', () => storageMocks)

function memorySummary(overrides: Partial<ProductMemoryItemSummary> = {}): ProductMemoryItemSummary {
  return {
    id: 'memory-1',
    title: 'Decision',
    category: 'decision',
    tags: ['alpha'],
    source_type: 'manual',
    source_record_id: '',
    status: 'active',
    pinned: false,
    summary: 'Summary',
    scope: 'global',
    project_id: null,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    ...overrides,
  }
}

function memoryDetail(overrides: Partial<ProductMemoryItemDetail> = {}): ProductMemoryItemDetail {
  return {
    ...memorySummary(),
    content: 'Stored content',
    merged_from_ids: [],
    ...overrides,
  }
}

function memoryResponse(items: ProductMemoryItemSummary[] = [], contextMarkdown = 'Remote memory'): {
  items: ProductMemoryItemSummary[]
  context_markdown: string
} {
  return { items, context_markdown: contextMarkdown }
}

function deferred<T>() {
  let resolve!: (value: T | PromiseLike<T>) => void
  let reject!: (reason?: unknown) => void
  const promise = new Promise<T>((resolvePromise, rejectPromise) => {
    resolve = resolvePromise
    reject = rejectPromise
  })
  return { promise, resolve, reject }
}

function makeWriteOptions(
  overrides: Partial<UseProductMemoryWriteActionsOptions> = {},
): UseProductMemoryWriteActionsOptions {
  return {
    currentProjectId: 'project-1',
    selectedMemoryItemId: 'memory-1',
    selectedMemoryItem: memoryDetail(),
    memoryLookupItems: [],
    memoryEditorMode: 'create',
    memoryDraft: {
      ...emptyMemoryDraft(),
      title: 'Decision',
      category: 'decision',
      content: 'Use a typed API client',
      tagsText: 'architecture, api',
      scope: 'project',
    },
    memoryAppendText: 'Additional context',
    setMemoryMessage: vi.fn(),
    clearMemoryMessage: vi.fn(),
    clearMemoryWriteError: vi.fn(),
    setMemoryWriteError: vi.fn(),
    showMemoryConflict: vi.fn(),
    clearMemoryConflict: vi.fn(),
    refreshMemory: vi.fn(async () => undefined),
    selectMemoryItemAndSync: vi.fn(async () => memoryDetail()),
    updateSelectedMemoryItem: vi.fn(),
    setMemoryAppendText: vi.fn(),
    setMemoryDraft: vi.fn(),
    resetEditor: vi.fn(),
    loadHistory: vi.fn(),
    ...overrides,
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  apiMocks.listProductMemory.mockResolvedValue(memoryResponse())
  apiMocks.checkMemoryConflicts.mockResolvedValue({ has_conflicts: false, conflicts: [], message: '' })
  apiMocks.createProductMemoryItem.mockResolvedValue(memoryDetail())
  apiMocks.updateProductMemoryItem.mockResolvedValue(memoryDetail())
  apiMocks.appendToProductMemoryItem.mockResolvedValue(memoryDetail())
  apiMocks.markMemoryStale.mockResolvedValue(memoryDetail())
  apiMocks.deleteProductMemoryItem.mockResolvedValue(memoryDetail())
  apiMocks.mergeProductMemoryItems.mockResolvedValue(memoryDetail({ id: 'merged-memory' }))
})

describe('useProductMemoryListState', () => {
  it('loads visible and lookup lists, then resets an invalidated selection after refresh', async () => {
    const selected = memoryDetail()
    const onSelectionInvalidated = vi.fn()
    apiMocks.listProductMemory.mockResolvedValue(memoryResponse([memorySummary()]))
    apiMocks.getProductMemoryItem.mockResolvedValue(selected)

    const { result } = renderHook(() =>
      useProductMemoryListState({
        currentProjectId: 'project-1',
        fallbackMemory: 'Fallback memory',
        onSelectionInvalidated,
      }),
    )

    await waitFor(() => expect(result.current.memoryHasLoaded).toBe(true))
    expect(result.current.memoryItems).toEqual([memorySummary()])
    expect(result.current.memoryLookupState).toBe('success')
    expect(result.current.memoryContext).toBe('Remote memory')

    await act(async () => {
      await result.current.selectMemoryItem('memory-1')
    })
    expect(result.current.selectedMemoryItemId).toBe('memory-1')

    apiMocks.listProductMemory.mockResolvedValue(memoryResponse([]))
    await act(async () => {
      await result.current.refreshMemory()
    })

    expect(result.current.selectedMemoryItemId).toBeNull()
    expect(result.current.selectedMemoryItem).toBeNull()
    expect(onSelectionInvalidated).toHaveBeenCalledTimes(1)
  })

  it('keeps the list usable when loading a selected item fails', async () => {
    apiMocks.getProductMemoryItem.mockRejectedValue(new Error('detail unavailable'))
    const { result } = renderHook(() =>
      useProductMemoryListState({ currentProjectId: null, fallbackMemory: 'Fallback memory' }),
    )

    await waitFor(() => expect(result.current.memoryHasLoaded).toBe(true))
    let selected: ProductMemoryItemDetail | null = memoryDetail()
    await act(async () => {
      selected = await result.current.selectMemoryItem('missing-memory')
    })

    expect(selected).toBeNull()
    expect(result.current.memoryError).toBe('detail unavailable')
    expect(result.current.selectedMemoryItem).toBeNull()
  })

  it('reloads with updated filters', async () => {
    const { result } = renderHook(() =>
      useProductMemoryListState({ currentProjectId: 'project-1', fallbackMemory: '' }),
    )
    await waitFor(() => expect(result.current.memoryHasLoaded).toBe(true))

    act(() => {
      result.current.setMemoryFilter('tag', 'release')
    })

    await waitFor(() =>
      expect(apiMocks.listProductMemory).toHaveBeenCalledWith(
        expect.objectContaining({ project_id: 'project-1', tag: 'release' }),
      ),
    )
  })

  it('keeps the latest reload state when an earlier reload fails after it', async () => {
    const { result } = renderHook(() =>
      useProductMemoryListState({ currentProjectId: 'project-1', fallbackMemory: '' }),
    )
    await waitFor(() => expect(result.current.memoryHasLoaded).toBe(true))

    const oldVisible = deferred<ReturnType<typeof memoryResponse>>()
    const oldLookup = deferred<ReturnType<typeof memoryResponse>>()
    const latestVisible = deferred<ReturnType<typeof memoryResponse>>()
    const latestLookup = deferred<ReturnType<typeof memoryResponse>>()
    apiMocks.listProductMemory
      .mockImplementationOnce(() => oldVisible.promise)
      .mockImplementationOnce(() => oldLookup.promise)
      .mockImplementationOnce(() => latestVisible.promise)
      .mockImplementationOnce(() => latestLookup.promise)

    let oldRefresh!: Promise<void>
    let latestRefresh!: Promise<void>
    act(() => {
      oldRefresh = result.current.refreshMemory()
      latestRefresh = result.current.refreshMemory()
    })

    await act(async () => {
      latestVisible.resolve(memoryResponse([memorySummary({ id: 'latest-memory' })], 'Latest context'))
      latestLookup.resolve(memoryResponse([memorySummary({ id: 'latest-lookup' })]))
      await latestRefresh
    })
    expect(result.current.memoryItems.map((item) => item.id)).toEqual(['latest-memory'])
    expect(result.current.memoryContext).toBe('Latest context')

    await act(async () => {
      oldVisible.reject(new Error('stale list failed'))
      oldLookup.resolve(memoryResponse([memorySummary({ id: 'stale-lookup' })]))
      await oldRefresh
    })
    expect(result.current.memoryItems.map((item) => item.id)).toEqual(['latest-memory'])
    expect(result.current.memoryLookupItems.map((item) => item.id)).toEqual(['latest-lookup'])
    expect(result.current.memoryError).toBe('')
    expect(result.current.memoryLoading).toBe(false)
  })

  it('keeps the latest selected detail when an earlier selection fails late', async () => {
    const { result } = renderHook(() =>
      useProductMemoryListState({ currentProjectId: null, fallbackMemory: '' }),
    )
    await waitFor(() => expect(result.current.memoryHasLoaded).toBe(true))

    const firstDetail = deferred<ProductMemoryItemDetail>()
    const latestDetail = deferred<ProductMemoryItemDetail>()
    apiMocks.getProductMemoryItem
      .mockImplementationOnce(() => firstDetail.promise)
      .mockImplementationOnce(() => latestDetail.promise)

    let firstSelection!: Promise<ProductMemoryItemDetail | null>
    let latestSelection!: Promise<ProductMemoryItemDetail | null>
    act(() => {
      firstSelection = result.current.selectMemoryItem('memory-a')
      latestSelection = result.current.selectMemoryItem('memory-b')
    })

    await act(async () => {
      latestDetail.resolve(memoryDetail({ id: 'memory-b', title: 'Latest detail' }))
      await latestSelection
    })
    expect(result.current.selectedMemoryItem?.id).toBe('memory-b')

    await act(async () => {
      firstDetail.reject(new Error('stale detail failed'))
      await firstSelection
    })
    expect(result.current.selectedMemoryItem?.id).toBe('memory-b')
    expect(result.current.memoryError).toBe('')
  })
})

describe('useProductMemoryFeedbackState', () => {
  it('transitions messages, write errors, and conflict feedback independently', () => {
    const { result } = renderHook(() => useProductMemoryFeedbackState())
    const conflicts: MemoryConflictItem[] = [
      { id: 'memory-2', title: 'Duplicate', category: 'decision', summary: '', status: 'active', pinned: false },
    ]

    act(() => {
      result.current.setMemoryMessage('Saved')
      result.current.setMemoryWriteError('Write failed')
      result.current.showMemoryConflict('Possible duplicate', conflicts)
    })
    expect(result.current.memoryMessage).toBe('Saved')
    expect(result.current.memoryWriteError).toBe('Write failed')
    expect(result.current.conflictItems).toEqual(conflicts)

    act(() => {
      result.current.clearMemoryMessage()
      result.current.clearMemoryWriteError()
      result.current.clearMemoryConflict()
    })
    expect(result.current.memoryMessage).toBe('')
    expect(result.current.memoryWriteError).toBe('')
    expect(result.current.conflictWarning).toBe('')
    expect(result.current.conflictItems).toEqual([])
  })
})

describe('useProductMemoryEditorState', () => {
  it('switches between create and edit drafts and clears append text during transitions', () => {
    const item = memoryDetail({ title: 'Existing decision', tags: ['architecture', 'api'] })
    const { result } = renderHook(() => useProductMemoryEditorState())

    act(() => {
      result.current.setMemoryAppendText('temporary append')
      result.current.enterEditModeFromItem(item)
    })
    expect(result.current.memoryEditorMode).toBe('edit')
    expect(result.current.memoryDraft.title).toBe('Existing decision')
    expect(result.current.memoryDraft.tagsText).toBe('architecture, api')
    expect(result.current.memoryAppendText).toBe('')

    act(() => {
      result.current.enterCreateMode({ ...emptyMemoryDraft(), title: 'New draft' })
      result.current.setMemoryAppendText('will reset')
      result.current.resetMemoryEditor()
    })
    expect(result.current.memoryEditorMode).toBe('create')
    expect(result.current.memoryDraft).toEqual(emptyMemoryDraft())
    expect(result.current.memoryAppendText).toBe('')
  })
})

describe('useProductMemoryWriteActions', () => {
  it('creates a memory item, refreshes the list, and synchronizes the selection', async () => {
    const options = makeWriteOptions()
    const { result } = renderHook(() => useProductMemoryWriteActions(options))

    await act(async () => {
      await result.current.handleMemorySave()
    })

    expect(apiMocks.checkMemoryConflicts).toHaveBeenCalledWith(expect.objectContaining({ tags: ['architecture', 'api'] }))
    expect(apiMocks.createProductMemoryItem).toHaveBeenCalledWith(
      expect.objectContaining({ project_id: 'project-1', scope: 'project' }),
    )
    expect(options.refreshMemory).toHaveBeenCalledTimes(1)
    expect(options.selectMemoryItemAndSync).toHaveBeenCalledWith('memory-1')
    expect(options.loadHistory).toHaveBeenCalledTimes(1)
    expect(result.current.memorySavePending).toBe(false)
  })

  it('rejects an empty draft and stops when conflict detection finds duplicates', async () => {
    const emptyOptions = makeWriteOptions({ memoryDraft: emptyMemoryDraft() })
    const { result: emptyResult } = renderHook(() => useProductMemoryWriteActions(emptyOptions))

    await act(async () => {
      await emptyResult.current.handleMemorySave()
    })
    expect(emptyOptions.setMemoryWriteError).toHaveBeenCalledWith('memory content is required')
    expect(apiMocks.createProductMemoryItem).not.toHaveBeenCalled()

    const conflictOptions = makeWriteOptions()
    apiMocks.checkMemoryConflicts.mockResolvedValue({
      has_conflicts: true,
      message: 'Duplicate found',
      conflicts: [{ id: 'memory-2' }],
    })
    const { result: conflictResult } = renderHook(() => useProductMemoryWriteActions(conflictOptions))
    await act(async () => {
      await conflictResult.current.handleMemorySave()
    })
    expect(conflictOptions.showMemoryConflict).toHaveBeenCalledWith('Duplicate found', [{ id: 'memory-2' }])
    expect(apiMocks.createProductMemoryItem).not.toHaveBeenCalled()
  })

  it('reports append failures without clearing the current draft', async () => {
    const options = makeWriteOptions()
    apiMocks.appendToProductMemoryItem.mockRejectedValue(new Error('append failed'))
    const { result } = renderHook(() => useProductMemoryWriteActions(options))

    await act(async () => {
      await result.current.handleMemoryAppend()
    })

    expect(options.setMemoryWriteError).toHaveBeenCalledWith('append failed')
    expect(options.setMemoryAppendText).not.toHaveBeenCalled()
    expect(options.refreshMemory).not.toHaveBeenCalled()
    expect(result.current.memorySavePending).toBe(false)
  })

  it('does not write a duplicate release-review suggestion', async () => {
    const options = makeWriteOptions({
      memoryLookupItems: [
        memorySummary({
          source_type: 'release_review',
          source_record_id: 'release-1',
          summary: 'Ship after regression checks',
        }),
      ],
    })
    const { result } = renderHook(() => useProductMemoryWriteActions(options))

    await act(async () => {
      await result.current.handleReleaseReviewMemoryAppend('Ship after regression checks', 'release-1')
    })

    expect(apiMocks.createProductMemoryItem).not.toHaveBeenCalled()
    expect(options.setMemoryMessage).toHaveBeenCalledTimes(1)
  })
})
