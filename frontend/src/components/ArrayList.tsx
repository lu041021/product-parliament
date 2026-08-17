export function renderArray(items: string[], emptyText: string) {
  if (!items.length) {
    return <p className="text-sm text-ink-500">{emptyText}</p>
  }
  return (
    <ul className="space-y-2">
      {items.map((item) => (
        <li key={item} className="rounded-lg border border-[var(--pp-accent-border)]/50 bg-[var(--pp-accent-soft)] px-3 py-2 text-sm text-ink-700">
          {item}
        </li>
      ))}
    </ul>
  )
}
