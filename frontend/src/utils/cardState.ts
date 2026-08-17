import type { Dispatch, SetStateAction } from 'react'
import type { CardDraft, GeneratedCardState, MemoryOmission, SpecToTasksData } from '../types'
import { loadCardDraft, loadProductMemory, saveCardDraft } from '../storage'
import { messageFromError } from './textFormatting'

export const DEFAULT_MEMORY = `# 项目背景
产品定位：面向个人开发者的 AI 产品构建工作台
当前技术栈：React + TypeScript + Vite / FastAPI / localStorage
已有核心功能：从想法到 PRD、任务拆解、编码提示词、代码审查
目录结构摘要：前端 / 后端分离，结果统一结构化输出
架构 / API / 组件规则：所有接口返回结构化 JSON，支持 SSE 流式输出
不允许破坏的功能：现有接口兼容性、局部状态持久化、友好错误提示
不想做的方向：数据库、账号系统、多用户协作、自动提交代码`

export function loadInitialMemory(): string {
  const stored = loadProductMemory()
  return stored.trim() ? stored : DEFAULT_MEMORY
}

export function createInitialCardState<T>(cardKey: 'idea' | 'council' | 'tech' | 'spec' | 'task' | 'review' | 'qa' | 'release'): GeneratedCardState<T> {
  const draft = loadCardDraft(cardKey)
  return {
    input: draft.input,
    status: draft.output.trim() ? 'success' : 'idle',
    error: '',
    markdown: draft.output,
    nextAction: draft.nextAction,
    data: null,
    streamText: '',
    historyRecordId: draft.historyRecordId ?? null,
    usedMemoryIds: draft.usedMemoryIds ?? [],
    memoryOmissions: draft.memoryOmissions ?? [],
  }
}

export function createInputOnlyCardState<T>(input: string): GeneratedCardState<T> {
  return {
    input,
    status: 'idle',
    error: '',
    markdown: '',
    nextAction: '',
    data: null,
    streamText: '',
    historyRecordId: null,
    usedMemoryIds: [],
    memoryOmissions: [],
  }
}

export function createRestoredCardState<T>(
  input: string,
  markdown: string,
  nextAction: string,
  data: T | null,
  metadata: {
    historyRecordId?: string | null
    usedMemoryIds?: string[]
    memoryOmissions?: MemoryOmission[]
  } = {},
): GeneratedCardState<T> {
  return {
    input,
    status: markdown.trim() || data ? 'success' : 'idle',
    error: '',
    markdown,
    nextAction,
    data,
    streamText: '',
    historyRecordId: metadata.historyRecordId ?? (data as T & { history_record_id?: string } | null)?.history_record_id ?? null,
    usedMemoryIds: metadata.usedMemoryIds ?? (data as T & { used_memory_ids?: string[] } | null)?.used_memory_ids ?? [],
    memoryOmissions: metadata.memoryOmissions ?? (data as T & { memory_omissions?: MemoryOmission[] } | null)?.memory_omissions ?? [],
  }
}

export function persistDraft(
  cardKey: 'idea' | 'council' | 'tech' | 'spec' | 'task' | 'review' | 'qa' | 'release',
  state: GeneratedCardState<any>,
): void {
  if (state.status === 'loading') return
  const draft: CardDraft = {
    input: state.input,
    output: state.markdown,
    nextAction: state.nextAction,
    updatedAt: new Date().toISOString(),
    historyRecordId: state.historyRecordId,
    usedMemoryIds: state.usedMemoryIds,
    memoryOmissions: state.memoryOmissions,
  }
  saveCardDraft(cardKey, draft)
}

export async function runCardGeneration<T>(
  setCard: Dispatch<SetStateAction<GeneratedCardState<T>>>,
  callApi: (onDelta: (chunk: string, accumulated: string) => void) => Promise<T>,
  getResult: (response: T) => {
    input: string
    markdown: string
    nextAction: string
    historyRecordId?: string | null
    usedMemoryIds?: string[]
    memoryOmissions?: MemoryOmission[]
  },
  options?: {
    preCall?: () => void
    onSuccess?: (response: T) => void
    onLoadHistory?: () => void
  },
): Promise<void> {
  setCard((current) => ({ ...current, status: 'loading', error: '', streamText: '' }))
  options?.preCall?.()
  try {
    const response = await callApi((chunk, accumulated) => {
      setCard((current) => ({
        ...current,
        status: 'loading',
        streamText: accumulated || current.streamText + chunk,
        markdown: accumulated || current.markdown,
      }))
    })
    const result = getResult(response)
    setCard((current) => ({
      ...current,
      input: result.input,
      status: 'success',
      error: '',
      markdown: result.markdown,
      nextAction: result.nextAction,
      data: response,
      streamText: '',
      historyRecordId: result.historyRecordId ?? current.historyRecordId ?? null,
      usedMemoryIds: result.usedMemoryIds ?? current.usedMemoryIds,
      memoryOmissions: result.memoryOmissions ?? current.memoryOmissions,
    }))
    options?.onSuccess?.(response)
    if (options?.onLoadHistory) void options.onLoadHistory()
  } catch (error) {
    setCard((current) => ({ ...current, status: 'error', error: messageFromError(error) }))
  }
}

export function formatSpecToTasksMarkdown(tasks: SpecToTasksData['tasks']): string {
  if (!tasks.length) {
    return ''
  }
  return tasks
    .map((task) => {
      const affectedFiles = task.affected_files.length
        ? task.affected_files.map((file) => `- ${file}`).join('\n')
        : '- 无'
      const acceptanceCriteria = task.acceptance_criteria.length
        ? task.acceptance_criteria.map((item) => `- ${item}`).join('\n')
        : '- 无'
      return [
        `## ${task.id}. ${task.title}`,
        task.goal,
        '### 相关文件',
        affectedFiles,
        '### 验收标准',
        acceptanceCriteria,
      ].join('\n\n')
    })
    .join('\n\n')
}
