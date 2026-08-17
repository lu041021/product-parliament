import { memo } from 'react'

type SidebarNavItem = {
  id: string
  label: string
  description: string
  shortcut: string
  group?: 'main' | 'aux'
}

type SidebarNavProps = {
  collapsed: boolean
  items: SidebarNavItem[]
  activeId: string
  onSelect: (id: string) => void
  onToggle: () => void
}

export const SidebarNav = memo(function SidebarNav({ collapsed, items, activeId, onSelect, onToggle }: SidebarNavProps) {
  const mainItems = items.filter((item) => item.group === 'main')
  const auxItems = items.filter((item) => item.group === 'aux')
  const ungroupedItems = items.filter((item) => !item.group)

  function renderMainItem(item: SidebarNavItem) {
    const active = item.id === activeId
    return (
      <button
        key={item.id}
        type="button"
        data-testid={`sidebar-nav-${item.id}`}
        aria-current={active ? 'page' : undefined}
        onClick={() => onSelect(item.id)}
        className={`relative flex w-full flex-col items-start rounded-[4px] px-3 py-1.5 text-left transition-colors duration-100 ${
          active
            ? 'bg-[var(--pp-accent-soft)]'
            : 'text-ink-600 hover:bg-[var(--pp-surface-3)] hover:text-ink-800'
        }`}
      >
        {active && (
          <span className="absolute left-0 top-1 bottom-1 w-[2px] rounded-full bg-[var(--pp-accent)]" aria-hidden="true" />
        )}
        <span
          className={`text-[12.5px] leading-5 ${active ? 'font-medium' : 'font-normal'}`}
          style={active ? { color: 'var(--pp-accent)' } : {}}
        >
          {item.label}
        </span>
        {!collapsed && item.description ? (
          <span className="mt-0 text-[10.5px] leading-4 text-ink-300 line-clamp-1">{item.description}</span>
        ) : null}
      </button>
    )
  }

  function renderAuxItem(item: SidebarNavItem) {
    const active = item.id === activeId
    return (
      <button
        key={item.id}
        type="button"
        data-testid={`sidebar-nav-${item.id}`}
        aria-current={active ? 'page' : undefined}
        onClick={() => onSelect(item.id)}
        className={`flex w-full items-center rounded-[4px] px-3 py-1 text-left transition-colors duration-100 ${
          active ? 'text-ink-500' : 'text-ink-300 hover:text-ink-500'
        }`}
      >
        <span className={`text-[11.5px] leading-5 ${active ? 'font-medium' : ''}`}>
          {item.label}
        </span>
      </button>
    )
  }

  return (
    <div className="flex h-full flex-col">
      {/* Brand header — minimal, recedes into chrome */}
      <div className="flex items-center justify-between border-b border-[var(--pp-border)] px-3 py-2">
        {!collapsed ? (
          <span className="text-[10px] font-semibold uppercase tracking-[0.2em] text-ink-300">
            Product Parliament
            <span className="sr-only">个人工作台</span>
          </span>
        ) : (
          <span className="text-[10px] font-semibold uppercase tracking-widest text-ink-300">PP</span>
        )}
        <button
          type="button"
          onClick={onToggle}
          className="rounded p-1 text-[11px] text-ink-300 hover:text-ink-500 transition-colors"
        >
          {collapsed ? '›' : '‹'}
        </button>
      </div>

      {/* Nav items */}
      <nav className="flex-1 overflow-y-auto p-1" data-testid="sidebar-primary-nav">
        {ungroupedItems.length > 0 && (
          <div className="mb-0.5 space-y-0.5">
            {ungroupedItems.map(renderMainItem)}
          </div>
        )}

        {mainItems.length > 0 && (
          <div className="mb-0.5 space-y-0.5">
            {mainItems.map(renderMainItem)}
          </div>
        )}

        {auxItems.length > 0 && (
          <div className="mt-2 space-y-0.5 border-t border-[var(--pp-border)] pt-2">
            {auxItems.map(renderAuxItem)}
          </div>
        )}
      </nav>

      {/* Footer — barely visible */}
      <div className="border-t border-[var(--pp-border)] px-3 py-1.5">
        <span className="text-[10px] text-ink-200">Ctrl+1–3</span>
      </div>
    </div>
  )
})
