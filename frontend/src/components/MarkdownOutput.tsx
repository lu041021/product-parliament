import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

type MarkdownOutputProps = {
  value: string
  className?: string
}

export function MarkdownOutput({ value, className = '' }: MarkdownOutputProps) {
  if (!value.trim()) {
    return (
      <div className={`pp-empty-state ${className}`}>
        <p className="text-sm text-ink-400">暂无输出</p>
      </div>
    )
  }

  return (
    <div className={`pp-markdown rounded-[var(--pp-r-card)] border border-[var(--pp-border)] bg-[var(--pp-surface-1)] p-5 text-sm leading-7 text-ink-800 ${className}`}>
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{value}</ReactMarkdown>
    </div>
  )
}


