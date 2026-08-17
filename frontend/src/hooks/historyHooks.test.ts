import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { HistoryRecordDetail, HistoryRecordSummary, ProductMemoryItemDetail } from '../types'
import { type TaskStatusFilter, useHistoryCollectionsState } from './useHistoryCollectionsState'
import { useHistoryMemoryActions } from './useHistoryMemoryActions'
import { useHistoryRehydrationState } from './useHistoryRehydrationState'
import { useHistorySelectionState } from './useHistorySelectionState'
import { useHistoryStatusActions } from './useHistoryStatusActions'

const apiMocks = vi.hoisted(() => ({
  getHistoryRecord: vi.fn(),
  listHistoryRecords: vi.fn(),
  updateTaskHistoryStatus: vi.fn(),
  updateIdeaAssetStatus: vi.fn(),
  addHistoryToProductMemory: vi.fn(),
}))

vi.mock('../api', () => apiMocks)

function historySummary(overrides: Partial<HistoryRecordSummary> = {}): HistoryRecordSummary {
  return {
    id: 'history-1',
    type: 'task',
    title: 'Task record',
    summary: 'Summary',
    status: 'todo',
    project_id: 'project-1',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    ...overrides,
  }
}

function historyDetail(overrides: Partial<HistoryRecordDetail> = {}): HistoryRecordDetail {
  return {
    ...historySummary(),
    source_input: 'Source input',
    generated_markdown: 'Generated markdown',
    structured_data: {},
    product_memory: '',
    ...overrides,
  }
}

function memoryDetail(overrides: Partial<ProductMemoryItemDetail> = {}): ProductMemoryItemDetail {
  return {
    id: 'memory-1',
    title: 'Memory from history',
    category: 'decision',
    tags: [],
    source_type: 'task',
    source_record_id: 'history-1',
    status: 'active',
    pinned: false,
    summary: 'Summary',
    scope: 'global',
    project_id: null,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    content: 'Memory content',
    merged_from_ids: [],
    ...overrides,
  }
}

function historyResponse(items: HistoryRecordSummary[], hasMore = false) {
  return { items, total: items.length, limit: 20, offset: 0, has_more: hasMore }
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

beforeEach(() => {
  vi.clearAllMocks()
  apiMocks.getHistoryRecord.mockResolvedValue(historyDetail())
  apiMocks.updateTaskHistoryStatus.mockResolvedValue(historyDetail({ status: 'done' }))
  apiMocks.updateIdeaAssetStatus.mockResolvedValue(historyDetail({ type: 'idea_asset', status: 'ready' }))
  apiMocks.addHistoryToProductMemory.mockResolvedValue(memoryDetail())
  apiMocks.listHistoryRecords.mockImplementation(async (options: { type?: string; offset?: number } = {}) => {
    if (options.type === 'idea_asset') return historyResponse([historySummary({ id: 'idea-1', type: 'idea_asset' })])
    if (options.type === 'task') return historyResponse([historySummary({ id: 'task-1', type: 'task' })])
    if (options.offset) return historyResponse([historySummary({ id: 'history-2' })])
    return historyResponse([historySummary()], true)
  })
})

describe('useHistoryStatusActions', () => {
  it('updates task collections, applies active filters, and synchronizes the selected detail', async () => {
    const setHistoryItems = vi.fn()
    const setTaskItems = vi.fn()
    const setSelectedTaskDetail = vi.fn()
    const options: Parameters<typeof useHistoryStatusActions>[0] = {
      taskStatusFilter: 'done',
      selectedTaskId: 'task-1',
      selectedIdeaId: null,
      setHistoryError: vi.fn(),
      setIdeaError: vi.fn(),
      setIdeaMessage: vi.fn(),
      setHistoryItems,
      setTaskItems,
      setIdeaAssetItems: vi.fn(),
      setSelectedTaskDetail,
      setSelectedIdeaId: vi.fn(),
      setSelectedIdeaDetail: vi.fn(),
      loadHistory: vi.fn(),
      loadIdeaAssets: vi.fn(),
    }
    const { result } = renderHook(() => useHistoryStatusActions(options))

    await act(async () => {
      await result.current.updateTaskStatus('task-1', 'done')
    })

    const historyUpdater = setHistoryItems.mock.calls[0][0] as (items: HistoryRecordSummary[]) => HistoryRecordSummary[]
    const taskUpdater = setTaskItems.mock.calls[0][0] as (items: HistoryRecordSummary[]) => HistoryRecordSummary[]
    expect(historyUpdater([historySummary({ id: 'task-1' })])[0].status).toBe('done')
    expect(taskUpdater([historySummary({ id: 'task-1' })])).toEqual([
      expect.objectContaining({ id: 'task-1', status: 'done' }),
    ])
    expect(setSelectedTaskDetail).toHaveBeenCalledWith(expect.objectContaining({ id: 'history-1', status: 'done' }))
    expect(options.loadHistory).toHaveBeenCalledTimes(1)
    expect(result.current.statusPendingId).toBeNull()
  })

  it('reports task status failures and clears parked idea selections', async () => {
    const setHistoryError = vi.fn()
    const taskOptions: Parameters<typeof useHistoryStatusActions>[0] = {
      taskStatusFilter: '',
      selectedTaskId: null,
      selectedIdeaId: null,
      setHistoryError,
      setIdeaError: vi.fn(),
      setIdeaMessage: vi.fn(),
      setHistoryItems: vi.fn(),
      setTaskItems: vi.fn(),
      setIdeaAssetItems: vi.fn(),
      setSelectedTaskDetail: vi.fn(),
      setSelectedIdeaId: vi.fn(),
      setSelectedIdeaDetail: vi.fn(),
      loadHistory: vi.fn(),
      loadIdeaAssets: vi.fn(),
    }
    apiMocks.updateTaskHistoryStatus.mockRejectedValue(new Error('status failed'))
    const { result } = renderHook(() => useHistoryStatusActions(taskOptions))
    await act(async () => {
      await result.current.updateTaskStatus('task-1', 'done')
    })
    expect(setHistoryError).toHaveBeenCalledWith('status failed')

    const setSelectedIdeaId = vi.fn()
    const setSelectedIdeaDetail = vi.fn()
    const ideaOptions = { ...taskOptions, selectedIdeaId: 'idea-1', setSelectedIdeaId, setSelectedIdeaDetail }
    apiMocks.updateIdeaAssetStatus.mockResolvedValue(historyDetail({ id: 'idea-1', type: 'idea_asset', status: 'parked' }))
    const { result: ideaResult } = renderHook(() => useHistoryStatusActions(ideaOptions))
    await act(async () => {
      await ideaResult.current.updateIdeaAssetStatus('idea-1', 'parked')
    })
    expect(setSelectedIdeaId).toHaveBeenCalledWith(null)
    expect(setSelectedIdeaDetail).toHaveBeenCalledWith(null)
    expect(ideaOptions.setIdeaMessage).toHaveBeenCalledTimes(1)
  })
})

describe('useHistorySelectionState', () => {
  it('auto-selects available records and clears selections when refreshed lists invalidate them', async () => {
    const idea = historySummary({ id: 'idea-1', type: 'idea_asset' })
    const task = historySummary({ id: 'task-1', type: 'task' })
    apiMocks.getHistoryRecord.mockImplementation(async (id: string) =>
      historyDetail({ id, type: id === 'idea-1' ? 'idea_asset' : 'task' }),
    )
    const { result, rerender } = renderHook(
      ({ ideaItems, taskItems }) => useHistorySelectionState({ ideaItems, taskItems }),
      { initialProps: { ideaItems: [idea], taskItems: [task] } },
    )

    await waitFor(() => expect(result.current.selectedIdeaDetail?.id).toBe('idea-1'))
    await waitFor(() => expect(result.current.selectedTaskDetail?.id).toBe('task-1'))

    rerender({ ideaItems: [], taskItems: [] })
    await waitFor(() => expect(result.current.selectedIdeaId).toBeNull())
    expect(result.current.selectedTaskId).toBeNull()
    expect(result.current.selectedIdeaDetail).toBeNull()
    expect(result.current.selectedTaskDetail).toBeNull()
  })

  it('keeps the latest idea detail and error state when an older selection fails late', async () => {
    const ideaA = historySummary({ id: 'idea-a', type: 'idea_asset' })
    const ideaB = historySummary({ id: 'idea-b', type: 'idea_asset' })
    apiMocks.getHistoryRecord.mockResolvedValue(historyDetail({ id: 'idea-a', type: 'idea_asset' }))
    const { result } = renderHook(() => useHistorySelectionState({ ideaItems: [ideaA, ideaB], taskItems: [] }))
    await waitFor(() => expect(result.current.selectedIdeaDetail?.id).toBe('idea-a'))

    const firstDetail = deferred<HistoryRecordDetail>()
    const latestDetail = deferred<HistoryRecordDetail>()
    apiMocks.getHistoryRecord
      .mockReset()
      .mockImplementationOnce(() => firstDetail.promise)
      .mockImplementationOnce(() => latestDetail.promise)

    act(() => {
      result.current.selectIdea('idea-a')
      result.current.selectIdea('idea-b')
    })
    await act(async () => {
      latestDetail.resolve(historyDetail({ id: 'idea-b', type: 'idea_asset', title: 'Latest idea' }))
      await latestDetail.promise
    })
    expect(result.current.selectedIdeaId).toBe('idea-b')
    expect(result.current.selectedIdeaDetail?.id).toBe('idea-b')

    await act(async () => {
      firstDetail.reject(new Error('stale idea failed'))
      await firstDetail.promise.catch(() => undefined)
    })
    expect(result.current.selectedIdeaDetail?.id).toBe('idea-b')
    expect(result.current.ideaDetailError).toBe('')
    expect(result.current.ideaDetailLoading).toBe(false)
  })

  it('invalidates an older idea detail request when the selected idea is set directly', async () => {
    const ideaA = historySummary({ id: 'idea-a', type: 'idea_asset' })
    const ideaB = historySummary({ id: 'idea-b', type: 'idea_asset' })
    apiMocks.getHistoryRecord.mockImplementation(async (id: string) => historyDetail({ id, type: 'idea_asset' }))
    const { result } = renderHook(() => useHistorySelectionState({ ideaItems: [ideaA, ideaB], taskItems: [] }))
    await waitFor(() => expect(result.current.selectedIdeaDetail?.id).toBe('idea-a'))

    const oldDetail = deferred<HistoryRecordDetail>()
    apiMocks.getHistoryRecord.mockReset()
    apiMocks.getHistoryRecord.mockReturnValueOnce(oldDetail.promise)

    act(() => {
      result.current.selectIdea('idea-a')
      result.current.setSelectedIdeaId('idea-b')
      result.current.setSelectedIdeaDetail(historyDetail({ id: 'idea-b', type: 'idea_asset', title: 'Current idea' }))
    })
    expect(result.current.selectedIdeaId).toBe('idea-b')
    expect(result.current.selectedIdeaDetail?.id).toBe('idea-b')
    expect(result.current.ideaDetailLoading).toBe(false)

    await act(async () => {
      oldDetail.resolve(historyDetail({ id: 'idea-a', type: 'idea_asset', title: 'Stale idea' }))
      await oldDetail.promise
    })
    expect(result.current.selectedIdeaId).toBe('idea-b')
    expect(result.current.selectedIdeaDetail?.id).toBe('idea-b')
    expect(result.current.ideaDetailError).toBe('')
    expect(result.current.ideaDetailLoading).toBe(false)
  })

  it('keeps direct idea selection state intact when an older detail request fails', async () => {
    const ideaA = historySummary({ id: 'idea-a', type: 'idea_asset' })
    const ideaB = historySummary({ id: 'idea-b', type: 'idea_asset' })
    apiMocks.getHistoryRecord.mockImplementation(async (id: string) => historyDetail({ id, type: 'idea_asset' }))
    const { result } = renderHook(() => useHistorySelectionState({ ideaItems: [ideaA, ideaB], taskItems: [] }))
    await waitFor(() => expect(result.current.selectedIdeaDetail?.id).toBe('idea-a'))

    const oldDetail = deferred<HistoryRecordDetail>()
    apiMocks.getHistoryRecord.mockReset()
    apiMocks.getHistoryRecord.mockReturnValueOnce(oldDetail.promise)

    act(() => {
      result.current.selectIdea('idea-a')
      result.current.setSelectedIdeaId('idea-b')
      result.current.setSelectedIdeaDetail(historyDetail({ id: 'idea-b', type: 'idea_asset', title: 'Current idea' }))
    })

    await act(async () => {
      oldDetail.reject(new Error('stale idea failed'))
      await oldDetail.promise.catch(() => undefined)
    })
    expect(result.current.selectedIdeaId).toBe('idea-b')
    expect(result.current.selectedIdeaDetail?.id).toBe('idea-b')
    expect(result.current.ideaDetailError).toBe('')
    expect(result.current.ideaDetailLoading).toBe(false)
  })

  it('invalidates older task detail requests when the selected task is set directly', async () => {
    const taskA = historySummary({ id: 'task-a', type: 'task' })
    const taskB = historySummary({ id: 'task-b', type: 'task' })
    apiMocks.getHistoryRecord.mockImplementation(async (id: string) => historyDetail({ id, type: 'task' }))
    const { result } = renderHook(() => useHistorySelectionState({ ideaItems: [], taskItems: [taskA, taskB] }))
    await waitFor(() => expect(result.current.selectedTaskDetail?.id).toBe('task-a'))

    const oldDetail = deferred<HistoryRecordDetail>()
    apiMocks.getHistoryRecord.mockReset()
    apiMocks.getHistoryRecord.mockReturnValueOnce(oldDetail.promise)

    act(() => {
      result.current.selectTask('task-a')
      result.current.setSelectedTaskId('task-b')
      result.current.setSelectedTaskDetail(historyDetail({ id: 'task-b', type: 'task', title: 'Current task' }))
    })
    expect(result.current.selectedTaskId).toBe('task-b')
    expect(result.current.selectedTaskDetail?.id).toBe('task-b')
    expect(result.current.taskDetailLoading).toBe(false)

    await act(async () => {
      oldDetail.resolve(historyDetail({ id: 'task-a', type: 'task', title: 'Stale task' }))
      await oldDetail.promise
    })
    expect(result.current.selectedTaskId).toBe('task-b')
    expect(result.current.selectedTaskDetail?.id).toBe('task-b')
    expect(result.current.taskDetailError).toBe('')
    expect(result.current.taskDetailLoading).toBe(false)
  })

  it('keeps direct task selection state intact when an older detail request fails', async () => {
    const taskA = historySummary({ id: 'task-a', type: 'task' })
    const taskB = historySummary({ id: 'task-b', type: 'task' })
    apiMocks.getHistoryRecord.mockImplementation(async (id: string) => historyDetail({ id, type: 'task' }))
    const { result } = renderHook(() => useHistorySelectionState({ ideaItems: [], taskItems: [taskA, taskB] }))
    await waitFor(() => expect(result.current.selectedTaskDetail?.id).toBe('task-a'))

    const oldDetail = deferred<HistoryRecordDetail>()
    apiMocks.getHistoryRecord.mockReset()
    apiMocks.getHistoryRecord.mockReturnValueOnce(oldDetail.promise)

    act(() => {
      result.current.selectTask('task-a')
      result.current.setSelectedTaskId('task-b')
      result.current.setSelectedTaskDetail(historyDetail({ id: 'task-b', type: 'task', title: 'Current task' }))
    })

    await act(async () => {
      oldDetail.reject(new Error('stale task failed'))
      await oldDetail.promise.catch(() => undefined)
    })
    expect(result.current.selectedTaskId).toBe('task-b')
    expect(result.current.selectedTaskDetail?.id).toBe('task-b')
    expect(result.current.taskDetailError).toBe('')
    expect(result.current.taskDetailLoading).toBe(false)
  })

  it('does not restore a cleared idea selection when its older detail request settles', async () => {
    const { result } = renderHook(() => useHistorySelectionState({ ideaItems: [], taskItems: [] }))
    const oldDetail = deferred<HistoryRecordDetail>()
    apiMocks.getHistoryRecord.mockReset()
    apiMocks.getHistoryRecord.mockReturnValueOnce(oldDetail.promise)

    act(() => {
      result.current.setSelectedIdeaId('idea-a')
      void result.current.loadIdeaDetail('idea-a')
      result.current.setSelectedIdeaId(null)
      result.current.setSelectedIdeaDetail(null)
    })

    await act(async () => {
      oldDetail.reject(new Error('stale idea failed'))
      await oldDetail.promise.catch(() => undefined)
    })
    expect(result.current.selectedIdeaId).toBeNull()
    expect(result.current.selectedIdeaDetail).toBeNull()
    expect(result.current.ideaDetailError).toBe('')
    expect(result.current.ideaDetailLoading).toBe(false)
  })
})

describe('useHistoryRehydrationState', () => {
  it('applies a fetched record and reports fetch failures', async () => {
    const setSelectedHistoryId = vi.fn()
    const setHistoryError = vi.fn()
    const onApplyRecord = vi.fn()
    const { result } = renderHook(() =>
      useHistoryRehydrationState({ setSelectedHistoryId, setHistoryError, onApplyRecord }),
    )

    await act(async () => {
      await result.current.refillFromHistory('history-1')
    })
    expect(setSelectedHistoryId).toHaveBeenCalledWith('history-1')
    expect(onApplyRecord).toHaveBeenCalledWith(expect.objectContaining({ id: 'history-1' }))

    apiMocks.getHistoryRecord.mockRejectedValue(new Error('record unavailable'))
    await act(async () => {
      await result.current.refillFromHistory('missing')
    })
    expect(setHistoryError).toHaveBeenLastCalledWith('record unavailable')
  })
})

describe('useHistoryMemoryActions', () => {
  it('adds a history record to memory, refreshes state, and surfaces write errors', async () => {
    const options: Parameters<typeof useHistoryMemoryActions>[0] = {
      historyItems: [historySummary({ id: 'task-1', type: 'task' })],
      setMemorySavePending: vi.fn(),
      setMemoryMessage: vi.fn(),
      clearMemoryMessage: vi.fn(),
      setMemoryWriteError: vi.fn(),
      clearMemoryWriteError: vi.fn(),
      setHistoryError: vi.fn(),
      refreshMemory: vi.fn(async () => undefined),
      selectMemoryItemAndSync: vi.fn(async () => memoryDetail()),
      loadHistory: vi.fn(),
    }
    const { result } = renderHook(() => useHistoryMemoryActions(options))

    await act(async () => {
      await result.current.appendHistoryToMemory('task-1')
    })
    expect(apiMocks.addHistoryToProductMemory).toHaveBeenCalledWith(expect.objectContaining({ history_record_id: 'task-1' }))
    expect(options.refreshMemory).toHaveBeenCalledTimes(1)
    expect(options.selectMemoryItemAndSync).toHaveBeenCalledWith('memory-1')
    expect(options.setMemorySavePending).toHaveBeenLastCalledWith(false)

    apiMocks.addHistoryToProductMemory.mockRejectedValue(new Error('memory write failed'))
    await act(async () => {
      await result.current.appendHistoryToMemory('task-1')
    })
    expect(options.setMemoryWriteError).toHaveBeenCalledWith('memory write failed')
    expect(options.setHistoryError).toHaveBeenCalledWith('memory write failed')
  })
})

describe('useHistoryCollectionsState', () => {
  it('loads collections, merges the next history page, and reloads filtered tasks after a project switch', async () => {
    const { result, rerender } = renderHook(
      ({ currentProjectId, taskStatusFilter }) => useHistoryCollectionsState({ currentProjectId, taskStatusFilter }),
      { initialProps: { currentProjectId: 'project-1', taskStatusFilter: '' as TaskStatusFilter } },
    )

    await waitFor(() => expect(result.current.historyStatus).toBe('success'))
    expect(result.current.historyHasMore).toBe(true)
    await act(async () => {
      await result.current.loadMoreHistory()
    })
    expect(result.current.historyItems.map((item) => item.id)).toEqual(['history-1', 'history-2'])

    rerender({ currentProjectId: 'project-2', taskStatusFilter: 'done' })
    await waitFor(() =>
      expect(apiMocks.listHistoryRecords).toHaveBeenCalledWith(
        expect.objectContaining({ project_id: 'project-2', type: 'task', status: 'done' }),
      ),
    )
  })

  it('reports idea collection load errors without failing the primary history list', async () => {
    const onIdeaLoadError = vi.fn()
    apiMocks.listHistoryRecords.mockImplementation(async (options: { type?: string } = {}) => {
      if (options.type === 'idea_asset') throw new Error('idea list failed')
      if (options.type === 'task') return historyResponse([])
      return historyResponse([historySummary()])
    })
    const { result } = renderHook(() =>
      useHistoryCollectionsState({ currentProjectId: null, taskStatusFilter: '', onIdeaLoadError }),
    )

    await waitFor(() => expect(result.current.historyStatus).toBe('success'))
    await waitFor(() => expect(onIdeaLoadError).toHaveBeenCalledWith('idea list failed'))
    expect(result.current.historyItems).toEqual([historySummary()])
  })

  it('keeps current project collections when old history, idea, and task requests settle late', async () => {
    const oldHistory = deferred<ReturnType<typeof historyResponse>>()
    const oldIdeas = deferred<ReturnType<typeof historyResponse>>()
    const oldTasks = deferred<ReturnType<typeof historyResponse>>()
    let holdOldProject = false
    apiMocks.listHistoryRecords.mockImplementation((options: { project_id?: string; type?: string } = {}) => {
      if (holdOldProject && options.project_id === 'project-a') {
        if (options.type === 'idea_asset') return oldIdeas.promise
        if (options.type === 'task') return oldTasks.promise
        return oldHistory.promise
      }
      if (options.project_id === 'project-b') {
        if (options.type === 'idea_asset') return Promise.resolve(historyResponse([historySummary({ id: 'idea-b', type: 'idea_asset' })]))
        if (options.type === 'task') return Promise.resolve(historyResponse([historySummary({ id: 'task-b', type: 'task', status: 'done' })]))
        return Promise.resolve(historyResponse([historySummary({ id: 'history-b' })]))
      }
      if (options.type === 'idea_asset') return Promise.resolve(historyResponse([historySummary({ id: 'idea-a', type: 'idea_asset' })]))
      if (options.type === 'task') return Promise.resolve(historyResponse([historySummary({ id: 'task-a', type: 'task' })]))
      return Promise.resolve(historyResponse([historySummary({ id: 'history-a' })]))
    })
    const { result, rerender } = renderHook(
      ({ currentProjectId, taskStatusFilter }) => useHistoryCollectionsState({ currentProjectId, taskStatusFilter }),
      { initialProps: { currentProjectId: 'project-a', taskStatusFilter: '' as TaskStatusFilter } },
    )
    await waitFor(() => expect(result.current.historyItems.map((item) => item.id)).toEqual(['history-a']))

    holdOldProject = true
    const loadOldHistory = result.current.loadHistory()
    const loadOldIdeas = result.current.loadIdeaAssets()
    const loadOldTasks = result.current.loadTaskRecords()
    rerender({ currentProjectId: 'project-b', taskStatusFilter: 'done' })
    await waitFor(() => expect(result.current.historyItems.map((item) => item.id)).toEqual(['history-b']))
    expect(result.current.ideaAssetItems.map((item) => item.id)).toEqual(['idea-b'])
    expect(result.current.taskItems.map((item) => item.id)).toEqual(['task-b'])

    await act(async () => {
      oldHistory.reject(new Error('stale history failed'))
      oldIdeas.resolve(historyResponse([historySummary({ id: 'idea-a-late', type: 'idea_asset' })]))
      oldTasks.reject(new Error('stale task failed'))
      await Promise.all([loadOldHistory, loadOldIdeas, loadOldTasks])
    })
    expect(result.current.historyItems.map((item) => item.id)).toEqual(['history-b'])
    expect(result.current.ideaAssetItems.map((item) => item.id)).toEqual(['idea-b'])
    expect(result.current.taskItems.map((item) => item.id)).toEqual(['task-b'])
    expect(result.current.historyError).toBe('')
  })
})
