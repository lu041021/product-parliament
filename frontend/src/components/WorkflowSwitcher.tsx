type WorkflowTab = {
  id: string
  label: string
  description: string
}

type WorkflowSwitcherProps = {
  title: string
  dataTestId?: string
  tabs: WorkflowTab[]
  activeId: string
  onSelect: (id: string) => void
}

export function WorkflowSwitcher({ title, dataTestId, tabs, activeId, onSelect }: WorkflowSwitcherProps) {
  const active = tabs.find((tab) => tab.id === activeId)
  return (
    <div className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-1" data-testid={dataTestId}>
      <span className="sr-only">{title}</span>
      <div className="pp-segmented">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => onSelect(tab.id)}
            className={`pp-segmented-item ${tab.id === activeId ? 'active' : ''}`}
          >
            {tab.label}
          </button>
        ))}
      </div>
      {active?.description ? (
        <span className="min-w-0 flex-1 truncate text-[11px] text-ink-400">{active.description}</span>
      ) : null}
    </div>
  )
}
