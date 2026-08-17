import { useState, type ReactNode } from 'react'
import type { CardStatus } from '../types'

type GeneratorCardProps = {
  step: string
  title: string
  description: string
  status: CardStatus
  error: string
  nextAction: string
  onGenerate: () => void
  onCancel?: () => void
  generateDisabled?: boolean
  cancelDisabled?: boolean
  generateLabel?: string
  showGenerateAction?: boolean
  onCopy?: () => void
  copyLabel?: string
  copyDisabled?: boolean
  children: ReactNode
}

export function GeneratorCard({
  step, title, description, status, error, nextAction, onGenerate, onCancel,
  generateDisabled = false, cancelDisabled = false,
  generateLabel = '生成',
  showGenerateAction = true, onCopy, copyLabel = '复制结果', copyDisabled = false, children,
}: GeneratorCardProps) {
  const isLoading = status === 'loading'
  const hasActions = showGenerateAction || onCopy
  const hasFooter = hasActions || Boolean(error) || Boolean(nextAction)

  const [copied, setCopied] = useState(false)
  const handleCopy = async () => {
    if (!onCopy) return
    await onCopy()
    setCopied(true)
    window.setTimeout(() => setCopied(false), 1600)
  }

  return (
    <section className="pp-workunit">
      {title || description ? (
        <header className="flex items-start gap-3 pb-3 border-b border-[var(--pp-border)]">
          <span className="mt-[3px] shrink-0 text-[11px] font-medium text-ink-300 w-4 text-right select-none leading-5">
            {step}
          </span>
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2.5">
              <h3 className="text-[15px] font-semibold leading-tight text-ink-900">{title}</h3>
              {isLoading ? (
                <span className="flex items-center gap-1 text-[11px] text-ink-400">
                  <span className="inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-[var(--pp-accent)]" />
                  生成中
                </span>
              ) : null}
            </div>
            <p className="mt-1 text-[12px] leading-5 text-ink-400">{description}</p>
          </div>
        </header>
      ) : null}

      <div className="pt-4">{children}</div>

      {hasFooter ? (
        <footer className="mt-4 space-y-2 border-t border-[var(--pp-border)] pt-3">
          {error ? (
            <div className="pp-error-state" role="alert">
              <span className="mt-0.5 shrink-0 text-red-400">!</span>
              <div className="min-w-0 flex-1">
                <p className="whitespace-pre-line text-sm leading-5 text-red-700">{error}</p>
              </div>
            </div>
          ) : null}
          {hasActions ? (
            <div className="flex flex-wrap items-center gap-2">
              {showGenerateAction ? (
                <button
                  type="button"
                  onClick={onGenerate}
                  disabled={isLoading || generateDisabled}
                  aria-label={isLoading ? '生成中…' : '生成'}
                  className="pp-btn-primary focus-visible:ring-2 focus-visible:ring-[var(--pp-accent-border)]"
                >
                  {isLoading ? '生成中…' : generateLabel}
                </button>
              ) : null}
              {isLoading && onCancel ? (
                <button
                  type="button"
                  onClick={onCancel}
                  disabled={cancelDisabled}
                  className="pp-btn-ghost focus-visible:ring-2 focus-visible:ring-[var(--pp-accent-border)] disabled:opacity-50"
                >
                  取消
                </button>
              ) : null}
              {onCopy ? (
                <button
                  type="button"
                  onClick={() => void handleCopy()}
                  disabled={copyDisabled}
                  className="pp-btn-ghost focus-visible:ring-2 focus-visible:ring-[var(--pp-accent-border)]"
                >
                  {copied ? '已复制' : copyLabel}
                </button>
              ) : null}
            </div>
          ) : null}
          {nextAction ? (
            <p className="text-[12px] leading-5 text-ink-400">
              <span className="text-ink-300">下一步：</span>{nextAction}
            </p>
          ) : null}
        </footer>
      ) : null}
    </section>
  )
}
