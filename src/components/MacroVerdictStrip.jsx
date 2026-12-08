import React, { useEffect, useState } from 'react'

// One badge per market tab of the Macro Regime Dashboard: its latest verdict,
// how long it has held and, when it changed recently, what it replaced. Data from
// /api/macro/summary (backend/macro_verdicts.py), which logs each tab's verdict
// per session; clicking a badge opens that tab.

const TONE = { pos: '#4caf50', neg: '#ef5350', warn: '#ffb74d' }
const RECENT_SESSIONS = 5

const dayFmt = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', timeZone: 'UTC' })
const fmt = d => (d ? dayFmt.format(new Date(`${d}T00:00:00Z`)) : '')

function sub(t) {
  if (!t.verdict) return 'not read yet · open the tab'
  if (t.previous && t.sessions_in_state <= RECENT_SESSIONS) return `changed ${fmt(t.changed_on)} · was ${t.previous}`
  if (t.since) return `since ${fmt(t.since)}`
  return `logged since ${fmt(t.logged_since)}`
}

export default function MacroVerdictStrip({ pf, activeTab, onOpen, refreshKey }) {
  const [tabs, setTabs] = useState(null)
  const [latest, setLatest] = useState(null)

  useEffect(() => {
    let live = true
    const load = () => pf('/api/macro/summary')
      .then(r => r.json())
      .then(d => {
        if (!live || !Array.isArray(d.tabs)) return
        setTabs(d.tabs)
        setLatest(d.tabs.reduce((m, t) => (t.as_of && t.as_of > (m || '') ? t.as_of : m), null))
      })
      .catch(() => {})
    load()
    // A tab's own load logs its verdict a moment after it opens; read again then,
    // and every few minutes while the page is open.
    const again = setTimeout(load, 8000)
    const every = setInterval(load, 5 * 60 * 1000)
    return () => { live = false; clearTimeout(again); clearInterval(every) }
  }, [pf, refreshKey])

  if (!tabs) return null
  return (
    <div className="macro-verdict-strip" role="list" aria-label="Latest verdict from each market tab">
      {tabs.map(t => {
        const color = TONE[t.tone]
        const stale = t.as_of && latest && t.as_of < latest
        const recent = t.previous && t.sessions_in_state <= RECENT_SESSIONS
        const title = [
          `${t.label}: ${t.verdict || 'no reading yet'}`,
          t.detail,
          t.as_of && `Reading for the ${fmt(t.as_of)} session${t.final ? '' : ' (session still open)'}`,
          t.previous && `Previously ${t.previous}, until ${fmt(t.changed_on)}`,
          'Click to open the tab',
        ].filter(Boolean).join('\n')
        return (
          <button key={t.tab} type="button" role="listitem" title={title} onClick={() => onOpen(t.tab)}
            className={`macro-verdict${activeTab === t.tab ? ' is-active' : ''}${t.verdict ? '' : ' is-empty'}`}
            style={{ borderTopColor: color || 'var(--grid-line)' }}>
            <span className="macro-verdict-label">{t.label}{recent && <span className="macro-verdict-new" aria-label="changed recently">●</span>}</span>
            <span className="macro-verdict-value" style={{ color }}>{t.verdict || '—'}</span>
            <span className="macro-verdict-sub">{sub(t)}{stale ? ` · as of ${fmt(t.as_of)}` : ''}</span>
          </button>
        )
      })}
    </div>
  )
}
