type TopStatusBarProps = {
  currentPhase: string
  currentStage: string
  activeObjectLabel: string
  activeObjectTitle: string
  activeObjectDim?: boolean
  nextAction: string
  serviceStatus: 'checking' | 'ok' | 'error'
  onNewIdea: () => void
  onContinueLast: () => void
  onVerifyLocal: () => void
  onRefreshHistory: () => void
  onRefreshMemory: () => void
}

export function TopStatusBar({
  currentPhase,
  currentStage,
  activeObjectLabel,
  activeObjectTitle,
  activeObjectDim,
  nextAction,
  serviceStatus,
  onNewIdea,
  onContinueLast,
  onRefreshHistory,
}: TopStatusBarProps) {
  return (
    <div className="flex h-10 items-center justify-between gap-4">
      <span className="sr-only">{activeObjectLabel}</span>

      {/* Left: breadcrumb — phase / stage · object */}
      <div className="flex min-w-0 items-center gap-1.5">
        <span className="text-[11px] font-semibold uppercase tracking-[0.16em] text-ink-400">
          {currentPhase}
        </span>
        {currentStage ? (
          <>
            <span className="text-ink-200 text-[10px] select-none">·</span>
            <span className="text-[12px] text-ink-500">{currentStage}</span>
          </>
        ) : null}
        {activeObjectTitle ? (
          <>
            <span className="text-ink-200 text-[10px] select-none">·</span>
            <span className={`max-w-[240px] truncate text-[12px] ${activeObjectDim ? 'text-ink-300' : 'font-medium text-ink-700'}`}>
              {activeObjectTitle}
            </span>
          </>
        ) : null}
        {serviceStatus === 'error' ? (
          <span
            className="ml-1 rounded px-1.5 py-0.5 text-[10px] font-medium"
            style={{
              background: 'rgba(181,71,60,0.07)',
              color: 'var(--pp-danger)',
              border: '1px solid rgba(181,71,60,0.22)',
            }}
          >
            服务异常
          </span>
        ) : null}
      </div>

      <span className="sr-only">{nextAction}</span>
      <div className="min-w-0 flex-1" />

      {/* Right: ghost actions + one quiet primary */}
      <div className="flex shrink-0 items-center gap-0.5">
        <button
          type="button"
          onClick={onRefreshHistory}
          className="rounded px-2.5 py-1.5 text-[11px] text-ink-300 transition-colors hover:text-ink-600"
        >
          刷新
        </button>
        <span className="h-3 w-px bg-[var(--pp-border)] mx-1" aria-hidden="true" />
        <button
          type="button"
          onClick={onNewIdea}
          className="rounded px-2.5 py-1.5 text-[11px] font-medium text-ink-500 transition-colors hover:text-ink-800"
        >
          新建
        </button>
        <button
          type="button"
          onClick={onContinueLast}
          className="ml-1 rounded px-3 py-1.5 text-[11px] font-semibold transition-colors"
          style={{ background: 'var(--pp-accent-soft)', color: 'var(--pp-accent)' }}
        >
          继续上次
        </button>
      </div>
    </div>
  )
}
