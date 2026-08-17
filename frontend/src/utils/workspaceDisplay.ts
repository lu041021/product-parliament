import type { IdeaAssetStatus, TaskRecordStatus } from '../types'
import type { TaskStatusFilter } from '../hooks/useHistoryCollectionsState'

export function ideaAssetStatusLabel(status: IdeaAssetStatus): string {
  switch (status) {
    case 'inbox':
      return 'Inbox'
    case 'reviewing':
      return 'Reviewing'
    case 'ready':
      return 'Ready'
    case 'parked':
      return 'Parked'
  }
}

export const taskStatusLabelMap: Record<TaskRecordStatus, string> = {
  todo: 'Todo',
  in_progress: 'In Progress',
  blocked: 'Blocked',
  done: 'Done',
}

export const taskStatusFilterOptions: Array<{ value: TaskStatusFilter; label: string }> = [
  { value: '', label: '全部状态' },
  { value: 'todo', label: 'Todo' },
  { value: 'in_progress', label: 'In Progress' },
  { value: 'blocked', label: 'Blocked' },
  { value: 'done', label: 'Done' },
]

export function normalizeTaskStatus(status: string): TaskRecordStatus {
  if (status === 'in_progress' || status === 'done' || status === 'blocked') {
    return status
  }
  return 'todo'
}

export function formatTimestamp(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return value
  }
  return date.toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}
