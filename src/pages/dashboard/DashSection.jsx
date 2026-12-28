import { useState } from 'react'

// Below-the-fold sections open and close from their header, which carries a
// one-line summary so a closed section still shows its key numbers. Each
// section remembers its state. Closed sections stay mounted (a <details> body
// is only hidden), so tables keep their sorting and filters; a chart drawn
// while hidden is resized when its section opens.
const SECTION_OPEN_KEY_PREFIX = 'dashboard_section_open_v1_'

const readSectionOpen = (id, fallback) => {
  if (typeof window === 'undefined') return fallback
  try {
    const saved = window.localStorage.getItem(`${SECTION_OPEN_KEY_PREFIX}${id}`)
    return saved == null ? fallback : saved === '1'
  } catch {
    return fallback
  }
}

export function DashSection({ id, title, summary, defaultOpen = false, children }) {
  const [open, setOpen] = useState(() => readSectionOpen(id, defaultOpen))
  const onToggle = (event) => {
    const next = event.currentTarget.open
    if (next === open) return
    setOpen(next)
    try {
      window.localStorage.setItem(`${SECTION_OPEN_KEY_PREFIX}${id}`, next ? '1' : '0')
    } catch {
      // Keep the choice for this visit when storage is blocked.
    }
    if (next) window.requestAnimationFrame(() => window.dispatchEvent(new Event('resize')))
  }
  return (
    <details className="dash-section" id={`dash-${id}`} open={open} onToggle={onToggle}>
      <summary className="dash-section-summary">
        <span className="dash-section-chevron" aria-hidden="true">▸</span>
        <h2 className="dash-section-title">{title}</h2>
        {summary && <span className="dash-section-glance">{summary}</span>}
      </summary>
      <div className="dash-section-body">{children}</div>
    </details>
  )
}

// One fact in a section header; tone colors the value.
export function Glance({ label, value, tone, title }) {
  if (value == null || value === '') return null
  return (
    <span className="dash-glance-item" title={title}>
      {label && <span className="dash-glance-label">{label}</span>}
      <span data-privacy-public={label === 'Sharpe' ? '' : undefined}
        className={tone ? `dash-glance-value is-${tone}` : 'dash-glance-value'}>{value}</span>
    </span>
  )
}
