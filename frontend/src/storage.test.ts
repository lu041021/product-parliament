import '@testing-library/jest-dom/vitest'
import { beforeEach, describe, expect, it } from 'vitest'
import {
  loadCardDraft,
  loadProductMemory,
  loadTextValue,
  loadWorkPackage,
  saveCardDraft,
  saveProductMemory,
  saveTextValue,
  saveWorkPackage,
} from './storage'

beforeEach(() => {
  localStorage.clear()
})

describe('storage', () => {
  it('saves and loads product memory', () => {
    saveProductMemory('memory block')
    expect(loadProductMemory()).toBe('memory block')
  })

  it('saves and loads generic text values', () => {
    saveTextValue('custom.key', 'value')
    expect(loadTextValue('custom.key')).toBe('value')
  })

  it('loads empty draft by default and persists drafts', () => {
    expect(loadCardDraft('idea')).toEqual({
      input: '',
      output: '',
      nextAction: '',
      updatedAt: '',
    })

    saveCardDraft('idea', {
      input: 'abc',
      output: 'xyz',
      nextAction: 'next',
      updatedAt: '2026-01-01T00:00:00.000Z',
    })

    expect(loadCardDraft('idea')).toEqual({
      input: 'abc',
      output: 'xyz',
      nextAction: 'next',
      updatedAt: '2026-01-01T00:00:00.000Z',
    })
  })
})

describe('WorkPackage storage', () => {
  it('returns empty defaults when nothing saved', () => {
    const wp = loadWorkPackage(null)
    expect(wp.projectId).toBeNull()
    expect(wp.prdMarkdown).toBe('')
    expect(wp.taskId).toBeNull()
    expect(wp.codingPrompt).toBe('')
  })

  it('partial save merges without overwriting other fields', () => {
    saveWorkPackage('proj-1', { prdMarkdown: 'PRD content' })
    saveWorkPackage('proj-1', { codingPrompt: 'coding prompt' })
    const wp = loadWorkPackage('proj-1')
    expect(wp.prdMarkdown).toBe('PRD content')
    expect(wp.codingPrompt).toBe('coding prompt')
    expect(wp.projectId).toBe('proj-1')
  })

  it('roundtrips full save and load', () => {
    saveWorkPackage('proj-2', {
      ideaId: 'idea-123',
      prdMarkdown: '# PRD',
      taskId: 'task-456',
      codingPrompt: 'prompt text',
    })
    const wp = loadWorkPackage('proj-2')
    expect(wp.ideaId).toBe('idea-123')
    expect(wp.prdMarkdown).toBe('# PRD')
    expect(wp.taskId).toBe('task-456')
    expect(wp.codingPrompt).toBe('prompt text')
    expect(wp.updatedAt).toBeTruthy()
  })

  it('isolates packages per project — different projectIds do not share state', () => {
    saveWorkPackage('proj-A', { prdMarkdown: 'PRD A' })
    saveWorkPackage('proj-B', { prdMarkdown: 'PRD B' })
    expect(loadWorkPackage('proj-A').prdMarkdown).toBe('PRD A')
    expect(loadWorkPackage('proj-B').prdMarkdown).toBe('PRD B')
    expect(loadWorkPackage(null).prdMarkdown).toBe('')
  })
})
