import type { ReactNode } from 'react'

// Lightweight, token-aligned status fragments shared by list/panel areas.
// Not a state-management layer — just presentational pieces so loading /
// empty / error read the same everywhere.

export function SkeletonRows({ rows = 3, className = '' }: { rows?: number; className?: string }) {
  return (
    <div className={`space-y-2 ${className}`} aria-hidden="true">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="pp-skeleton-row">
          <div className="pp-skeleton-line w-2/3" />
          <div className="pp-skeleton-line mt-2 w-2/5" />
        </div>
      ))}
    </div>
  )
}

export function EmptyState({
  title,
  hint,
  action,
}: {
  title: string
  hint?: string
  action?: ReactNode
}) {
  return (
    <div className="pp-empty-state">
      <p className="text-sm font-medium text-ink-600">{title}</p>
      {hint ? <p className="mt-1 text-xs leading-5 text-ink-400">{hint}</p> : null}
      {action ? <div className="mt-3 flex flex-wrap items-center gap-2">{action}</div> : null}
    </div>
  )
}

export function ErrorState({
  message,
  onRetry,
  retryLabel = '重试',
}: {
  message: string
  onRetry?: () => void
  retryLabel?: string
}) {
  return (
    <div className="pp-error-state" role="alert">
      <span className="mt-0.5 shrink-0 text-red-400">!</span>
      <div className="min-w-0 flex-1">
        <p className="whitespace-pre-line text-sm leading-5 text-red-700">{message}</p>
      </div>
      {onRetry ? (
        <button type="button" onClick={onRetry} className="pp-btn-secondary shrink-0 px-2.5 py-1 text-xs">
          {retryLabel}
        </button>
      ) : null}
    </div>
  )
}
