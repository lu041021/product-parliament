// Translate raw browser/network errors into product-facing Chinese.
// Backend already returns Chinese messages (see api.ts readResponseError),
// so those pass through untouched — only the raw fetch-rejection strings
// that browsers emit when the local service is unreachable are rewritten.
const OFFLINE_HINTS = [
  'failed to fetch',
  'networkerror',
  'network error',
  'load failed',
  'fetch failed',
  'err_connection',
  'connection refused',
]

export function isUserAbort(error: unknown): boolean {
  if (error instanceof Error && error.name === 'AbortError') return true
  if (error instanceof Error && error.message === 'user_abort') return true
  if (error instanceof Error && error.message === 'user_cancelled') return true
  return false
}

export function isTimeout(error: unknown): boolean {
  return error instanceof Error && error.message === 'request_timeout'
}

export function friendlyError(error: unknown, fallback = '操作失败，请稍后再试'): string {
  if (isUserAbort(error)) return '已取消'
  if (isTimeout(error)) return '请求超时，请稍后重试'
  const raw = error instanceof Error ? error.message : typeof error === 'string' ? error : ''
  const message = raw.trim()
  if (!message) {
    return fallback
  }
  const lower = message.toLowerCase()
  if (OFFLINE_HINTS.some((hint) => lower.includes(hint))) {
    return '当前无法连接本地服务，请确认后端已启动后重试'
  }
  return message
}
