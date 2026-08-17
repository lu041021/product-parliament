import type { CardDraft, CardKey, WorkPackage } from './types'

const STORAGE_PREFIX = 'product_parliament'
const PRODUCT_MEMORY_KEY = `${STORAGE_PREFIX}.product_memory`

function isBrowser(): boolean {
  return typeof window !== 'undefined' && typeof window.localStorage !== 'undefined'
}

function readJson<T>(key: string, fallback: T): T {
  if (!isBrowser()) {
    return fallback
  }
  const raw = window.localStorage.getItem(key)
  if (!raw) {
    return fallback
  }
  try {
    return JSON.parse(raw) as T
  } catch {
    return fallback
  }
}

function writeJson(key: string, value: unknown): void {
  if (!isBrowser()) {
    return
  }
  window.localStorage.setItem(key, JSON.stringify(value))
}

export function loadProductMemory(): string {
  return readJson<string>(PRODUCT_MEMORY_KEY, '')
}

export function saveProductMemory(value: string): void {
  writeJson(PRODUCT_MEMORY_KEY, value)
}

export function loadTextValue(key: string, fallback = ''): string {
  return readJson<string>(`${STORAGE_PREFIX}.${key}`, fallback)
}

export function saveTextValue(key: string, value: string): void {
  writeJson(`${STORAGE_PREFIX}.${key}`, value)
}

function draftKey(cardKey: CardKey): string {
  return `${STORAGE_PREFIX}.draft.${cardKey}`
}

export function loadCardDraft(cardKey: CardKey): CardDraft {
  return readJson<CardDraft>(draftKey(cardKey), {
    input: '',
    output: '',
    nextAction: '',
    updatedAt: '',
  })
}

export function saveCardDraft(cardKey: CardKey, draft: CardDraft): void {
  writeJson(draftKey(cardKey), draft)
}

const EMPTY_WORK_PACKAGE: WorkPackage = {
  projectId: null,
  ideaId: null,
  prdMarkdown: '',
  techPlanMarkdown: '',
  taskId: null,
  taskInput: '',
  codingPrompt: '',
  reviewOriginalTask: '',
  reviewAcceptanceCriteria: '',
  reviewConclusion: '',
  releaseMarkdown: '',
  updatedAt: '',
}

function workPackageKey(projectId: string | null): string {
  return `${STORAGE_PREFIX}.work_package.${projectId ?? 'global'}`
}

export function loadWorkPackage(projectId: string | null): WorkPackage {
  return readJson<WorkPackage>(workPackageKey(projectId), { ...EMPTY_WORK_PACKAGE, projectId })
}

export function saveWorkPackage(projectId: string | null, patch: Partial<WorkPackage>): void {
  const current = loadWorkPackage(projectId)
  writeJson(workPackageKey(projectId), { ...current, ...patch, projectId, updatedAt: new Date().toISOString() })
}
