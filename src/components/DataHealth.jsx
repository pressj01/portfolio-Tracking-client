import React, { useCallback, useEffect, useState } from 'react'

// Data health window for the Macro Regime Dashboard: whether each source is
// current, the live connections, the records the app builds itself and the
// latest database backup. Read-only; built by /api/data-health
// (backend/data_health.py grades each item green / amber / grey).

const DOT = { green: '#4caf50', amber: '#ffb74d', grey: '#78909c' }
const label = { fontSize: '0.68rem', fontWeight: 700, letterSpacing: 0.8, textTransform: 'uppercase', color: 'var(--text-dim-2)', margin: '14px 0 4px' }
const th = { textAlign: 'left', padding: '3px 8px 3px 0', fontSize: '0.62rem', color: 'var(--text-dim-2)', fontWeight: 600, textTransform: 'uppercase', letterSpacing: 0.5 }
const td = { padding: '4px 8px 4px 0', fontSize: '0.8rem', verticalAlign: 'top' }
const dim = { color: 'var(--text-dim-2)' }

function Dot({ s }) {
  return <span aria-label={s} title={s} style={{ display: 'inline-block', width: 9, height: 9, borderRadius: '50%', background: DOT[s] || DOT.grey, marginRight: 8, flexShrink: 0 }} />
}

function Reveal({ title, children }) {
  const [open, setOpen] = useState(false)
  return (
    <div style={{ marginTop: 8 }}>
      <button onClick={() => setOpen(v => !v)} aria-expanded={open}
        style={{ background: 'none', border: 'none', color: 'var(--accent)', cursor: 'pointer', padding: 0, fontSize: '0.78rem', textAlign: 'left' }}>
        {open ? '▾' : '▸'} {title}
      </button>
      {open && <div style={{ fontSize: '0.8rem', lineHeight: 1.55, background: 'rgba(128,128,128,0.08)', border: '1px solid var(--grid-line)', borderRadius: 6, padding: '0.5rem 0.9rem', marginTop: 6 }}>{children}</div>}
    </div>
  )
}

export function DataHealthModal({ pf, onClose }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    setBusy(true)
    setError(null)
    pf('/api/data-health')
      .then(r => r.json())
      .then(d => { if (d.error) setError(d.error); else setData(d) })
      .catch(e => setError(e.message))
      .finally(() => setBusy(false))
  }, [pf])

  useEffect(() => { load() }, [load])
  useEffect(() => {
    const onKey = e => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const h = data?.headline
  return (
    <div onClick={onClose} style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', zIndex: 1000, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
      <div role="dialog" aria-modal="true" aria-labelledby="data-health-title" onClick={e => e.stopPropagation()}
        style={{ background: 'var(--card-bg, #121a2b)', border: '1px solid var(--grid-line)', borderRadius: 10, maxWidth: 1000, width: '100%', maxHeight: '88vh', overflowY: 'auto', padding: '1.1rem 1.4rem' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
          <div id="data-health-title" style={{ fontSize: '1.1rem', fontWeight: 800 }}>Data health</div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            {data && <span style={{ fontSize: '0.72rem', ...dim }}>checked {data.checked_at}</span>}
            <button className="btn btn-secondary" style={{ fontSize: '0.72rem', padding: '2px 10px' }} disabled={busy} onClick={load}>{busy ? 'Checking...' : 'Check again'}</button>
            <button onClick={onClose} aria-label="Close" style={{ background: 'none', border: 'none', color: 'var(--text-dim)', fontSize: '1.2rem', cursor: 'pointer' }}>×</button>
          </div>
        </div>
        {error && <p style={{ color: 'var(--neg-2)', fontSize: '0.85rem' }}>Could not check: {error}</p>}
        {!data && !error && <p style={{ ...dim, fontSize: '0.85rem' }}>Checking...</p>}
        {data && (
          <>
            <div style={{ fontSize: '0.85rem', marginTop: 4 }}>
              <span style={{ color: DOT[h.status], fontWeight: 700 }}>{h.text}</span>
              <span style={{ color: 'var(--text-dim)' }}> Green = current · amber = old or had a problem · grey = not loaded yet.</span>
            </div>

            <div style={label}>Saved data, by source</div>
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                <thead><tr><th style={th}>Source</th><th style={th}>Used on</th><th style={th}>Last updated</th><th style={th}>Came from</th><th style={th}>Notes</th></tr></thead>
                <tbody>
                  {data.sources.map(r => (
                    <tr key={r.name}>
                      <td style={{ ...td, fontWeight: 600 }}><div style={{ display: 'flex', alignItems: 'center' }}><Dot s={r.status} />{r.name}</div></td>
                      <td style={{ ...td, ...dim }}>{r.used_on}</td>
                      <td style={{ ...td, whiteSpace: 'nowrap' }}>{r.updated ? <><strong>{r.updated}</strong><span style={dim}> · {r.updated_age}</span></> : <span style={dim}>--</span>}</td>
                      <td style={{ ...td, ...dim }}>{r.came_from || ''}</td>
                      <td style={{ ...td, ...dim, color: r.status === 'amber' ? DOT.amber : 'var(--text-dim-2)' }}>{r.notes || ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div style={label}>Live connections</div>
            {data.connections.map(c => (
              <div key={c.name} style={{ display: 'flex', alignItems: 'center', fontSize: '0.82rem', padding: '3px 0', gap: 8 }}>
                <Dot s={c.status} /><span style={{ fontWeight: 600, minWidth: 320 }}>{c.name}</span><span style={{ color: 'var(--text-dim)' }}>{c.text}</span>
              </div>
            ))}

            <div style={label}>Records the app builds itself</div>
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead><tr><th style={th}>Record</th><th style={{ ...th, textAlign: 'right' }}>Entries</th><th style={th}>&nbsp;From</th><th style={th}>Latest</th><th style={th}>Notes</th></tr></thead>
              <tbody>
                {data.records.map(r => (
                  <tr key={r.name}>
                    <td style={td}><div style={{ display: 'flex', alignItems: 'center' }}><Dot s={r.status} />{r.name}</div></td>
                    <td style={{ ...td, textAlign: 'right', whiteSpace: 'nowrap' }}>{r.entries.toLocaleString()} {r.unit}</td>
                    <td style={{ ...td, whiteSpace: 'nowrap' }}>&nbsp;{r.first || '--'}</td>
                    <td style={{ ...td, whiteSpace: 'nowrap' }}>{r.latest || '--'}</td>
                    <td style={{ ...td, ...dim }}>{r.note || ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            <div style={label}>Backup</div>
            <div style={{ display: 'flex', alignItems: 'center', fontSize: '0.85rem', fontWeight: 600 }}><Dot s={data.backup.status} />{data.backup.text}{data.backup.latest ? ` (${data.backup.latest})` : ''}.</div>
            <div style={{ fontSize: '0.78rem', color: 'var(--text-dim)', marginTop: 4 }}>
              Folder: {data.backup.folder}. The app saves a copy of its whole database there before imports and other bulk changes, keeping the most recent few per portfolio. Settings → Database Backups lists them.
            </div>

            <Reveal title="What this window checks">
              <ul style={{ paddingLeft: '1.2rem', margin: '0.3rem 0' }}>
                <li><strong>Saved data, by source</strong> - each set of data the dashboard tabs use. <strong>Last updated</strong> is when the app last fetched it. A source is amber when its newest data point is older than that source normally runs (about 4 days for daily prices, allowing for weekends; 10 days for the weekly Fed and CFTC reports) or when part of it failed on the last load. Grey just means that tab has not been opened since the app started - most dashboard data is held in memory and fetched when a tab first opens.</li>
                <li><strong>Live connections</strong> - the data services and whether they are answering. Tiingo pauses itself after hitting its hourly limit; Yahoo fills in meanwhile, so the tabs keep working.</li>
                <li><strong>Records the app builds itself</strong> - data with no free history, which the app saves one day at a time for backtesting: the breadth log (final row written after each close), the SPX skew log (market hours only), CBOE put/call, IV rank, and the day&apos;s fundamentals. Amber means the latest entry is behind the last finished trading session.</li>
                <li><strong>Backup</strong> - the newest automatic database copy. Amber if there is none in the last 30 days.</li>
              </ul>
            </Reveal>
            <p style={{ fontSize: '0.74rem', ...dim, margin: '10px 0 0' }}>Describes the app&apos;s data only.</p>
          </>
        )}
      </div>
    </div>
  )
}

export function DataHealthButton({ pf }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button className="btn btn-secondary" style={{ fontSize: '0.78rem', padding: '3px 12px' }} onClick={() => setOpen(true)}>
        ≡ Data health
      </button>
      {open && <DataHealthModal pf={pf} onClose={() => setOpen(false)} />}
    </>
  )
}
