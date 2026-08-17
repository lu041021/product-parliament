import { useState } from 'react'
import type { ReactNode } from 'react'

type WorkspaceShellProps = {
  topBar: ReactNode
  sidebar: ReactNode
  contextRail: ReactNode
  children: ReactNode
}

export function WorkspaceShell({ topBar, sidebar, contextRail, children }: WorkspaceShellProps) {
  const [drawerOpen, setDrawerOpen] = useState(false)

  return (
    <div className="min-h-screen min-w-[1024px] text-ink-900" style={{ background: 'var(--pp-bg)' }}>
      <div className="flex min-h-screen flex-col">
        {/* Command strip — chrome, sits back against app bg */}
        <div
          className="border-b border-[var(--pp-border)]"
          style={{ background: 'var(--pp-surface-2)' }}
        >
          <div className="flex items-center px-3 sm:px-4">
            <div className="flex-1 min-w-0">{topBar}</div>
            <span className="mx-3 h-3.5 w-px bg-[var(--pp-border-strong)] opacity-50" aria-hidden="true" />
            <button
              type="button"
              aria-pressed={drawerOpen}
              onClick={() => setDrawerOpen((o) => !o)}
              className={`shrink-0 rounded px-2.5 py-1 text-[11px] font-medium tracking-[0.04em] uppercase transition-colors ${
                drawerOpen
                  ? 'text-[var(--pp-accent)]'
                  : 'text-ink-400 hover:text-ink-600'
              }`}
              style={drawerOpen ? { background: 'var(--pp-accent-soft)' } : {}}
            >
              上下文
            </button>
          </div>
        </div>

        {/* Three-column: sidebar | main workbench | inspector drawer */}
        <div className="flex min-h-0 flex-1 gap-1.5 p-1.5">
          {/* Mode rail — chrome, muted surface */}
          <aside className="w-[220px] shrink-0 min-h-0 overflow-hidden pp-shell-chrome">
            {sidebar}
          </aside>

          {/* Main workbench — sole visual protagonist */}
          <main className="pp-scrollbar min-w-0 flex-1 min-h-0 overflow-auto pp-shell-main p-5 sm:p-6">
            {children}
          </main>

          {/* Inspector rail — chrome, hidden until toggled */}
          <aside
            inert={drawerOpen ? undefined : true}
            className={`min-h-0 overflow-hidden pp-shell-chrome transition-all duration-200 ${
              drawerOpen ? 'w-[260px] shrink-0 opacity-100' : 'w-0 border-0 opacity-0 p-0'
            }`}
          >
            {contextRail}
          </aside>
        </div>
      </div>
    </div>
  )
}
