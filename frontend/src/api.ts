import type {
  AgentParliamentData,
  AgentParliamentRequest,
  CouncilFlowData,
  DeliveryPackageData,
  FixPromptData,
  HistoryListResponse,
  HistoryRecordDetail,
  IdeaAssetStatus,
  IdeaToSpecData,
  MemoryConflictCheckResponse,
  ProductMemoryCategory,
  ProductMemoryItemDetail,
  ProductMemoryListResponse,
  ProductMemoryScope,
  ProductMemoryStatus,
  Project,
  ProjectListResponse,
  ReleaseReviewData,
  ReviewCodeChangeData,
  SpecToTasksData,
  TaskRecordStatus,
  TaskToCodingPromptData,
  TechPlanData,
  TestChecklistData,
} from './types'

export function getApiBaseUrl(): string {
  if (typeof window !== 'undefined') {
    const desktopUrl = window.desktopShell?.config?.backendUrl?.trim()
    if (desktopUrl) {
      return desktopUrl
    }
  }

  return import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'
}

const API_BASE_URL = getApiBaseUrl()

export const GENERATION_TIMEOUT_MS = 120_000
export const AGENT_PARLIAMENT_TIMEOUT_MS = 180_000

type StreamHandlers = {
  onDelta?: (chunk: string, accumulated: string) => void
  onEvent?: (eventName: string, payload: unknown) => void
  signal?: AbortSignal
  timeoutMs?: number
}

async function readResponseError(response: Response): Promise<string> {
  try {
    const payload = (await response.json()) as { error?: unknown; detail?: unknown }
    if (typeof payload.error === 'string' && payload.error) {
      return payload.error
    }
    if (typeof payload.detail === 'string' && payload.detail) {
      return payload.detail
    }
  } catch {
    // ignore parse failures
  }
  return `请求失败 (${response.status})`
}

async function parseSse<T>(response: Response, handlers: StreamHandlers = {}): Promise<T> {
  if (!response.body) {
    throw new Error('流式响应不可用')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  try {
    while (true) {
      const { done, value } = await reader.read()
      buffer += decoder.decode(value ?? new Uint8Array(), { stream: !done })

      let hasDelta = false
      let lastDeltaChunk = ''
      let lastDeltaAccumulated = ''

      let boundary = buffer.indexOf('\n\n')
      while (boundary !== -1) {
        const rawEvent = buffer.slice(0, boundary)
        buffer = buffer.slice(boundary + 2)

        let eventName = 'message'
        const dataLines: string[] = []
        for (const line of rawEvent.split('\n')) {
          if (line.startsWith('event:')) {
            eventName = line.slice(6).trim()
            continue
          }
          if (line.startsWith('data:')) {
            dataLines.push(line.slice(5).trim())
          }
        }

        const dataText = dataLines.join('\n').trim()
        if (!dataText) {
          boundary = buffer.indexOf('\n\n')
          continue
        }

        if (eventName === 'delta') {
          const payload = JSON.parse(dataText) as { chunk?: string; accumulated?: string }
          lastDeltaChunk += payload.chunk ?? ''
          lastDeltaAccumulated = payload.accumulated ?? lastDeltaAccumulated
          hasDelta = true
        } else if (eventName === 'final') {
          if (hasDelta) handlers.onDelta?.(lastDeltaChunk, lastDeltaAccumulated)
          return JSON.parse(dataText) as T
        } else if (eventName === 'error') {
          const payload = JSON.parse(dataText) as { error?: string }
          throw new Error(payload.error || '流式生成失败')
        } else {
          handlers.onEvent?.(eventName, JSON.parse(dataText))
        }

        boundary = buffer.indexOf('\n\n')
      }

      if (hasDelta) {
        handlers.onDelta?.(lastDeltaChunk, lastDeltaAccumulated)
      }

      if (done) {
        break
      }
    }
  } finally {
    reader.releaseLock()
  }

  throw new Error('流式响应未返回最终结果')
}

async function requestJson<TBody, TResult>(
  path: string,
  body: TBody,
  handlers: StreamHandlers = {},
): Promise<TResult> {
  const { signal: callerSignal, timeoutMs = GENERATION_TIMEOUT_MS, ...sseHandlers } = handlers

  // Build a combined signal: caller abort OR built-in timeout
  const timeoutController = new AbortController()
  let timedOut = false
  const timeoutId = setTimeout(() => {
    timedOut = true
    timeoutController.abort()
  }, timeoutMs)

  let removeCallerAbortListener: (() => void) | undefined
  if (callerSignal) {
    const onCallerAbort = () => timeoutController.abort(callerSignal.reason)
    if (callerSignal.aborted) {
      onCallerAbort()
    } else {
      callerSignal.addEventListener('abort', onCallerAbort, { once: true })
      removeCallerAbortListener = () => callerSignal.removeEventListener('abort', onCallerAbort)
    }
  }

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
      },
      body: JSON.stringify(body),
      signal: timeoutController.signal,
    })

    if (!response.ok) {
      throw new Error(await readResponseError(response))
    }

    const contentType = response.headers.get('content-type') ?? ''
    if (contentType.includes('text/event-stream')) {
      return (await parseSse<TResult>(response, sseHandlers)) as TResult
    }

    return (await response.json()) as TResult
  } catch (err) {
    if (timedOut) {
      throw new Error('request_timeout')
    }
    throw err
  } finally {
    clearTimeout(timeoutId)
    removeCallerAbortListener?.()
  }
}

async function requestGet<TResult>(path: string): Promise<TResult> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
  })

  if (!response.ok) {
    throw new Error(await readResponseError(response))
  }

  return (await response.json()) as TResult
}

async function requestPatch<TBody, TResult>(path: string, body?: TBody): Promise<TResult> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  })

  if (!response.ok) {
    throw new Error(await readResponseError(response))
  }

  return (await response.json()) as TResult
}

async function requestDelete<TResult>(path: string): Promise<TResult> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: 'DELETE',
    headers: { Accept: 'application/json' },
  })

  if (!response.ok) {
    throw new Error(await readResponseError(response))
  }

  return (await response.json()) as TResult
}

export type IdeaToSpecRequest = {
  idea: string
  product_memory: string
} & GenerationLineageRequest

export type SpecToTasksRequest = {
  prd: string
  product_memory: string
} & GenerationLineageRequest

export type PrdToTechPlanRequest = {
  prd: string
  product_memory: string
} & GenerationLineageRequest

export type CouncilFlowRequest = {
  idea: string
  prd: string
  tech_plan: string
  task: string
  contextual_memory: string
  project_id?: string | null
}

export type GenerationLineageRequest = {
  project_id?: string | null
  source_record_id?: string | null
  source_record_ids?: string[]
  parent_record_id?: string | null
}

export type TaskToCodingPromptRequest = {
  task: string
  product_memory: string
  related_files: string[]
} & GenerationLineageRequest

export type ReviewCodeChangeRequest = {
  original_task: string
  acceptance_criteria: string[]
  diff_or_code: string
  product_memory?: string
  diff_source?: string
  diff_source_ref?: string
} & GenerationLineageRequest

export type CreateIdeaAssetRequest = {
  title: string
  description: string
  status?: IdeaAssetStatus
  project_id?: string
}

export type UpdateIdeaAssetStatusRequest = {
  status: IdeaAssetStatus
}

export type CreateProductMemoryItemRequest = {
  title: string
  category: ProductMemoryCategory
  content: string
  tags: string[]
  source_type?: string
  source_record_id?: string
  pinned?: boolean
  scope?: ProductMemoryScope
  project_id?: string | null
}

export type UpdateProductMemoryItemRequest = {
  title?: string
  category?: ProductMemoryCategory
  content?: string
  tags?: string[]
  pinned?: boolean
  status?: ProductMemoryStatus
  scope?: ProductMemoryScope
}

export type AppendToProductMemoryItemRequest = {
  content: string
  tags?: string[]
  source_type?: string
  source_record_id?: string
}

export type AddHistoryToProductMemoryRequest = {
  history_record_id: string
  category?: ProductMemoryCategory
  pinned?: boolean
  scope?: ProductMemoryScope
  project_id?: string | null
}

export type MergeProductMemoryItemsRequest = {
  item_ids: string[]
  title: string
  category: ProductMemoryCategory
  tags: string[]
  pinned?: boolean
}

export type ProductMemoryFilters = {
  category?: ProductMemoryCategory | ''
  status?: ProductMemoryStatus | ''
  pinned?: 'all' | 'pinned' | 'unpinned'
  tag?: string
  project_id?: string | null
}

export type TestChecklistRequest = {
  feature_name: string
  prd: string
  tasks: string
  change_summary: string
  product_memory: string
} & GenerationLineageRequest

export type ReleaseReviewRequest = {
  feature_name: string
  completed_work: string
  pending_work: string
  known_issues: string
  next_suggestions: string
  qa_checklist: string
  review_summary: string
  product_memory: string
} & GenerationLineageRequest

export type UpdateTaskStatusRequest = {
  status: TaskRecordStatus
}

export async function ideaToSpec(
  body: IdeaToSpecRequest,
  handlers: StreamHandlers = {},
): Promise<IdeaToSpecData> {
  return requestJson<IdeaToSpecRequest, IdeaToSpecData>(
    '/api/v1/product-parliament/idea-to-spec',
    body,
    handlers,
  )
}

export async function prdToTechPlan(
  body: PrdToTechPlanRequest,
  handlers: StreamHandlers = {},
): Promise<TechPlanData> {
  return requestJson<PrdToTechPlanRequest, TechPlanData>(
    '/api/v1/product-parliament/prd-to-tech-plan',
    body,
    handlers,
  )
}

export async function councilFlow(
  body: CouncilFlowRequest,
  handlers: StreamHandlers = {},
): Promise<CouncilFlowData> {
  return requestJson<CouncilFlowRequest, CouncilFlowData>('/api/v1/product-parliament/council-flow', body, handlers)
}

export async function specToTasks(
  body: SpecToTasksRequest,
  handlers: StreamHandlers = {},
): Promise<SpecToTasksData> {
  return requestJson<SpecToTasksRequest, SpecToTasksData>(
    '/api/v1/product-parliament/spec-to-tasks',
    body,
    handlers,
  )
}

export async function taskToCodingPrompt(
  body: TaskToCodingPromptRequest,
  handlers: StreamHandlers = {},
): Promise<TaskToCodingPromptData> {
  return requestJson<TaskToCodingPromptRequest, TaskToCodingPromptData>(
    '/api/v1/product-parliament/task-to-coding-prompt',
    body,
    handlers,
  )
}

export async function reviewCodeChange(
  body: ReviewCodeChangeRequest,
  handlers: StreamHandlers = {},
): Promise<ReviewCodeChangeData> {
  return requestJson<ReviewCodeChangeRequest, ReviewCodeChangeData>(
    '/api/v1/product-parliament/review-code-change',
    body,
    handlers,
  )
}

export async function testChecklist(
  body: TestChecklistRequest,
  handlers: StreamHandlers = {},
): Promise<TestChecklistData> {
  return requestJson<TestChecklistRequest, TestChecklistData>(
    '/api/v1/product-parliament/test-checklist',
    body,
    handlers,
  )
}

export async function releaseReview(
  body: ReleaseReviewRequest,
  handlers: StreamHandlers = {},
): Promise<ReleaseReviewData> {
  return requestJson<ReleaseReviewRequest, ReleaseReviewData>(
    '/api/v1/product-parliament/release-review',
    body,
    handlers,
  )
}

export async function listHistoryRecords(
  options: { limit?: number; offset?: number; type?: string; status?: string; project_id?: string } = {},
): Promise<HistoryListResponse> {
  const { limit = 12, offset = 0, type, status, project_id } = options
  const search = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  if (type) {
    search.set('type', type)
  }
  if (status) {
    search.set('status', status)
  }
  if (project_id) {
    search.set('project_id', project_id)
  }
  return requestGet<HistoryListResponse>(`/api/v1/product-parliament/history?${search.toString()}`)
}

export async function createIdeaAsset(body: CreateIdeaAssetRequest): Promise<HistoryRecordDetail> {
  return requestJson<CreateIdeaAssetRequest, HistoryRecordDetail>('/api/v1/product-parliament/ideas', body)
}

export async function updateIdeaAssetStatus(
  recordId: string,
  body: UpdateIdeaAssetStatusRequest,
): Promise<HistoryRecordDetail> {
  return requestPatch<UpdateIdeaAssetStatusRequest, HistoryRecordDetail>(
    `/api/v1/product-parliament/ideas/${recordId}/status`,
    body,
  )
}

export async function getHistoryRecord(recordId: string): Promise<HistoryRecordDetail> {
  return requestGet<HistoryRecordDetail>(`/api/v1/product-parliament/history/${recordId}`)
}

export async function updateTaskHistoryStatus(
  recordId: string,
  body: UpdateTaskStatusRequest,
): Promise<HistoryRecordDetail> {
  return requestPatch<UpdateTaskStatusRequest, HistoryRecordDetail>(
    `/api/v1/product-parliament/history/${recordId}/status`,
    body,
  )
}

export async function listProductMemory(
  filters: ProductMemoryFilters = {},
): Promise<ProductMemoryListResponse> {
  const search = new URLSearchParams()
  if (filters.category) {
    search.set('category', filters.category)
  }
  if (filters.status !== undefined) {
    search.set('status', filters.status)
  }
  if (filters.pinned === 'pinned') {
    search.set('pinned', 'true')
  }
  if (filters.pinned === 'unpinned') {
    search.set('pinned', 'false')
  }
  if (filters.tag?.trim()) {
    search.set('tag', filters.tag.trim())
  }
  if (filters.project_id) {
    search.set('project_id', filters.project_id)
  }
  const suffix = search.toString()
  return requestGet<ProductMemoryListResponse>(
    `/api/v1/product-parliament/product-memory${suffix ? `?${suffix}` : ''}`,
  )
}

export async function getProductMemoryItem(itemId: string): Promise<ProductMemoryItemDetail> {
  return requestGet<ProductMemoryItemDetail>(`/api/v1/product-parliament/product-memory/${itemId}`)
}

export async function createProductMemoryItem(
  body: CreateProductMemoryItemRequest,
): Promise<ProductMemoryItemDetail> {
  return requestJson<CreateProductMemoryItemRequest, ProductMemoryItemDetail>(
    '/api/v1/product-parliament/product-memory',
    body,
  )
}

export async function updateProductMemoryItem(
  itemId: string,
  body: UpdateProductMemoryItemRequest,
): Promise<ProductMemoryItemDetail> {
  return requestPatch<UpdateProductMemoryItemRequest, ProductMemoryItemDetail>(
    `/api/v1/product-parliament/product-memory/${itemId}`,
    body,
  )
}

export async function appendToProductMemoryItem(
  itemId: string,
  body: AppendToProductMemoryItemRequest,
): Promise<ProductMemoryItemDetail> {
  return requestJson<AppendToProductMemoryItemRequest, ProductMemoryItemDetail>(
    `/api/v1/product-parliament/product-memory/${itemId}/append`,
    body,
  )
}

export async function archiveProductMemoryItem(itemId: string): Promise<ProductMemoryItemDetail> {
  return requestPatch<undefined, ProductMemoryItemDetail>(
    `/api/v1/product-parliament/product-memory/${itemId}/archive`,
  )
}

export async function deleteProductMemoryItem(itemId: string): Promise<{ success: boolean; id: string }> {
  return requestDelete<{ success: boolean; id: string }>(`/api/v1/product-parliament/product-memory/${itemId}`)
}

export async function mergeProductMemoryItems(
  body: MergeProductMemoryItemsRequest,
): Promise<ProductMemoryItemDetail> {
  return requestJson<MergeProductMemoryItemsRequest, ProductMemoryItemDetail>(
    '/api/v1/product-parliament/product-memory/merge',
    body,
  )
}

export async function addHistoryToProductMemory(
  body: AddHistoryToProductMemoryRequest,
): Promise<ProductMemoryItemDetail> {
  return requestJson<AddHistoryToProductMemoryRequest, ProductMemoryItemDetail>(
    '/api/v1/product-parliament/product-memory/from-history',
    body,
  )
}

export async function checkMemoryConflicts(
  body: CreateProductMemoryItemRequest,
): Promise<MemoryConflictCheckResponse> {
  return requestJson<CreateProductMemoryItemRequest, MemoryConflictCheckResponse>(
    '/api/v1/product-parliament/product-memory/check-conflicts',
    body,
  )
}

export async function markMemoryStale(itemId: string): Promise<ProductMemoryItemDetail> {
  return requestPatch<undefined, ProductMemoryItemDetail>(
    `/api/v1/product-parliament/product-memory/${itemId}/stale`,
  )
}

export type FixPromptRequest = {
  original_task: string
  acceptance_criteria: string[]
  diff_summary?: string
  must_fix: string[]
}

export async function generateFixPrompt(body: FixPromptRequest): Promise<FixPromptData> {
  return requestJson<FixPromptRequest, FixPromptData>('/api/v1/product-parliament/fix-prompt', body)
}

export type DeliveryPackageRequest = {
  prd_summary?: string
  task?: string
  coding_prompt?: string
  acceptance_criteria?: string[]
  review_conclusion?: string
  must_fix?: string[]
  qa_checklist?: string
  retrospective?: string
  memory_context?: string
  project_id?: string | null
  history_record_id?: string | null
}

export async function buildDeliveryPackage(body: DeliveryPackageRequest): Promise<DeliveryPackageData> {
  return requestJson<DeliveryPackageRequest, DeliveryPackageData>(
    '/api/v1/product-parliament/delivery-package',
    body,
  )
}

export type ModelConfigResponse = {
  envReady: boolean
  apiKeyConfigured: boolean
  apiKeyPreview: string
  model: string
  baseUrl: string
  availableModels: string[]
  availableProviders: string[]
  requiresRestart: boolean
}

export type SaveModelConfigRequest = {
  apiKey?: string
  model?: string
  baseUrl?: string
}

export type SaveModelConfigResponse = {
  ok: boolean
  message: string
  apiKeyPreview: string
  requiresRestart: boolean
}

export type TestModelConfigRequest = {
  apiKey?: string
  model?: string
  baseUrl?: string
}

export type TestModelConfigResponse = {
  ok: boolean
  message: string
  model: string
  apiKeyPreview: string
}

export async function getModelConfig(): Promise<ModelConfigResponse> {
  return requestGet<ModelConfigResponse>('/api/v1/product-parliament/settings/model-config')
}

export async function saveModelConfig(body: SaveModelConfigRequest): Promise<SaveModelConfigResponse> {
  const response = await fetch(`${API_BASE_URL}/api/v1/product-parliament/settings/model-config`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(body),
  })
  if (!response.ok) {
    throw new Error(await readResponseError(response))
  }
  return (await response.json()) as SaveModelConfigResponse
}

export async function testModelConfig(body: TestModelConfigRequest): Promise<TestModelConfigResponse> {
  const response = await fetch(`${API_BASE_URL}/api/v1/product-parliament/settings/model-config/test`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(body),
  })
  if (!response.ok) {
    throw new Error(await readResponseError(response))
  }
  return (await response.json()) as TestModelConfigResponse
}

export type CreateProjectRequest = {
  name: string
  description?: string
  status?: 'active' | 'paused' | 'archived'
  repository_path?: string
}

export type UpdateProjectRequest = {
  name?: string
  description?: string
  status?: 'active' | 'paused' | 'archived'
  repository_path?: string
}

export async function listProjects(): Promise<ProjectListResponse> {
  return requestGet<ProjectListResponse>('/api/v1/product-parliament/projects')
}

export async function createProject(body: CreateProjectRequest): Promise<Project> {
  return requestJson<CreateProjectRequest, Project>('/api/v1/product-parliament/projects', body)
}

export async function updateProject(projectId: string, body: UpdateProjectRequest): Promise<Project> {
  return requestPatch<UpdateProjectRequest, Project>(`/api/v1/product-parliament/projects/${projectId}`, body)
}

export type ProjectRepositorySnapshot = {
  repository_path: string
  branch: string
  status: string
  diff: string
  fetched_at: string
  source: 'local_git_readonly'
  file_path?: string
  file_content?: string
}

export async function readProjectRepository(
  projectId: string,
  filePath?: string,
): Promise<ProjectRepositorySnapshot> {
  const search = filePath?.trim() ? `?file_path=${encodeURIComponent(filePath.trim())}` : ''
  return requestGet<ProjectRepositorySnapshot>(
    `/api/v1/product-parliament/projects/${projectId}/repository${search}`,
  )
}

export async function agentParliamentRun(
  body: AgentParliamentRequest,
  handlers: StreamHandlers = {},
): Promise<AgentParliamentData> {
  return requestJson<AgentParliamentRequest, AgentParliamentData>(
    '/api/v1/product-parliament/agent-parliament/run',
    body,
    { ...handlers, timeoutMs: handlers.timeoutMs ?? AGENT_PARLIAMENT_TIMEOUT_MS },
  )
}
