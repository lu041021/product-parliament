type NextActionBannerProps = {
  text: string
}

// A quiet next-step cue, not a marketing banner. Left-rule emphasis, no gradient.
export function NextActionBanner({ text }: NextActionBannerProps) {
  if (!text.trim()) {
    return null
  }

  return (
    <div className="pp-verdict px-4 py-2.5 text-sm text-ink-700">
      <span className="mr-2 text-[11px] font-semibold uppercase tracking-[0.16em] text-ink-400">
        下一步
      </span>
      <span className="font-medium">{text}</span>
    </div>
  )
}
