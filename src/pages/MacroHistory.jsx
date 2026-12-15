// Macro History: the long view of rates, credit, inflation, the economy,
// liquidity and financial conditions, from FRED (backend/macro_history.py).
//
// One section is open at a time; opening another closes it, and clicking the
// open one closes it too. Rates opens first. A section's data is fetched the
// first time it is opened. The open section lives in the address
// (?section=credit, or ?section=none with all closed) so it survives a reload.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { NavLink, useSearchParams } from 'react-router-dom'
import { useProfileFetch } from '../context/ProfileContext'
import ThemedPlot from '../components/ThemedPlot'
import {
  MACRO_DEFAULT_SECTION,
  MACRO_TIME_FRAMES,
  formatMacroChange,
  formatMacroDate,
  formatMacroValue,
  macroAxisFormat,
  pointsInTimeFrame,
  readMacroTimeFrame,
  timeFrameById,
  writeMacroTimeFrame,
} from '../utils/macroHistory'
import './MacroHistory.css'

const LINE_COLOR = '#2ec4a6'
const FILL_COLOR = 'rgba(46,196,166,0.10)'
const AVERAGES = [
  { years: '10', label: '10-yr avg', color: '#5b8def', dash: 'dash' },
  { years: '20', label: '20-yr avg', color: '#b388ff', dash: 'dash' },
  { years: '50', label: '50-yr avg', color: '#ffa726', dash: 'dash' },
]
const CLOSED = 'none'
const PLOT_CONFIG = { displayModeBar: false, responsive: true, doubleClick: 'reset' }

function yearOf(iso) {
  return iso ? iso.slice(0, 4) : ''
}

function SeriesChart({ series, frameId }) {
  const points = useMemo(() => pointsInTimeFrame(series.points, frameId), [series.points, frameId])
  if (points.length < 2) return <div className="mh-chart-empty">Not enough history to chart.</div>

  const x = points.map(p => p[0])
  const y = points.map(p => p[1])
  const low = Math.min(...y)
  const high = Math.max(...y)
  const pad = (high - low) * 0.08 || Math.abs(high) * 0.05 || 1
  const range = [low - pad, high + pad]
  const fmt = macroAxisFormat(series.kind)
  const shapes = AVERAGES
    .map(avg => ({ avg, value: series.averages?.[avg.years] }))
    .filter(({ value }) => value != null && value >= range[0] && value <= range[1])
    .map(({ avg, value }) => ({
      type: 'line', xref: 'paper', x0: 0, x1: 1, y0: value, y1: value,
      line: { color: avg.color, width: 1.2, dash: avg.dash },
    }))

  return (
    <ThemedPlot
      themeSurface
      data={[
        // An invisible floor at the bottom of the view gives the line a filled area.
        { type: 'scatter', mode: 'lines', x, y: x.map(() => range[0]), line: { width: 0 }, hoverinfo: 'skip', showlegend: false },
        {
          type: 'scatter', mode: 'lines', x, y, name: series.name,
          line: { color: LINE_COLOR, width: 1.6 }, fill: 'tonexty', fillcolor: FILL_COLOR,
          hovertemplate: `%{x|%b %Y}<br>${fmt.hover}<extra></extra>`,
        },
        {
          type: 'scatter', mode: 'markers', x: [x[x.length - 1]], y: [y[y.length - 1]],
          marker: { color: LINE_COLOR, size: 7 }, hovertemplate: `Latest %{x|%b %d %Y}<br>${fmt.hover}<extra></extra>`,
        },
      ]}
      layout={{
        autosize: true, height: 230, margin: { t: 8, r: 14, b: 34, l: 62 },
        showlegend: false, hovermode: 'closest', dragmode: 'zoom',
        // Zoom resets when the time frame changes.
        uirevision: `${series.id}-${frameId}`,
        xaxis: { type: 'date' },
        yaxis: { ...fmt.axis, range, fixedrange: false },
        shapes,
      }}
      config={PLOT_CONFIG}
      useResizeHandler
      style={{ width: '100%' }}
    />
  )
}

function SeriesCard({ series, frameId }) {
  if (series.latest == null) {
    return (
      <div className="card mh-card">
        <div className="mh-card-head"><h3>{series.name} <span className="mh-id">{series.id}</span></h3></div>
        <p className="mh-dim">FRED returned no data for this series.</p>
      </div>
    )
  }
  const since = yearOf(series.first_date)
  return (
    <div className="card mh-card">
      <div className="mh-card-head">
        <h3>{series.name} <span className="mh-id">{series.id}</span></h3>
        <span className="mh-dim">since {since} · latest {formatMacroDate(series.latest_date)}{series.stale ? ' · saved copy (FRED unreachable)' : ''}</span>
      </div>
      <div className="mh-card-figures">
        <span className="mh-latest">{formatMacroValue(series.kind, series.latest)}</span>
        <span className="mh-range">
          range since {since}: <b>{formatMacroValue(series.kind, series.low)} to {formatMacroValue(series.kind, series.high)}</b><br />
          1-yr change {formatMacroChange(series.kind, series.change_1y)}
        </span>
      </div>
      <div className="mh-averages">
        {AVERAGES.map(avg => {
          const value = series.averages?.[avg.years]
          return (
            <span key={avg.years}>
              <span style={{ color: avg.color }}>{avg.label}</span>{' '}
              {value == null
                ? <span className="mh-dim">— (data starts {since})</span>
                : <><b style={{ color: avg.color }}>{formatMacroValue(series.kind, value)}</b> <span className="mh-dim">today</span> <b>{formatMacroChange(series.kind, series.latest - value)}</b></>}
            </span>
          )
        })}
      </div>
      <SeriesChart series={series} frameId={frameId} />
      <div className="mh-about">
        <div className="mh-about-label">What it is</div>
        <p>{series.about}</p>
      </div>
    </div>
  )
}

function TimeFrameBar({ frameId, onChange }) {
  return (
    <div className="mh-frames" role="group" aria-label="Chart time frame">
      <span className="mh-dim">Time frame</span>
      {MACRO_TIME_FRAMES.map(frame => (
        <button
          key={frame.id}
          type="button"
          className={`mh-frame${frame.id === frameId ? ' active' : ''}`}
          aria-pressed={frame.id === frameId}
          onClick={() => onChange(frame.id)}
        >
          {frame.label}
        </button>
      ))}
      <span className="mh-dim mh-frames-hint">Drag across a chart to zoom in; double-click it to zoom back out.</span>
    </div>
  )
}

function SectionBody({ data, loading, error, frameId, onFrameChange, onRetry }) {
  if (error && !data) {
    return (
      <div className="alert alert-error">
        Couldn&apos;t load this section: {error}{' '}
        <button type="button" className="btn btn-secondary" onClick={onRetry}>Try again</button>
      </div>
    )
  }
  if (!data) return <div className="mh-dim mh-loading" aria-busy="true"><span className="spinner" /> Loading from FRED…</div>
  if (data.fred_key_required) {
    return (
      <div className="alert alert-info">
        Macro History reads from FRED (St. Louis Fed), which needs a free API key.
        Add one under <NavLink to="/settings">Settings → FRED Economic Data</NavLink>, then come back to this page.
      </div>
    )
  }
  return (
    <>
      <TimeFrameBar frameId={frameId} onChange={onFrameChange} />
      {data.errors?.length > 0 && (
        <div className="alert alert-warning">FRED didn&apos;t return: {data.errors.join('; ')}.</div>
      )}
      {loading && <div className="mh-dim">Refreshing…</div>}
      <div className="mh-grid">
        {data.series.map(series => <SeriesCard key={series.id} series={series} frameId={frameId} />)}
      </div>
    </>
  )
}

export default function MacroHistory() {
  const pf = useProfileFetch()
  const [searchParams, setSearchParams] = useSearchParams()
  const [sections, setSections] = useState(null)
  const [bySection, setBySection] = useState({})
  const [loading, setLoading] = useState({})
  const [errors, setErrors] = useState({})
  const [frameId, setFrameId] = useState(readMacroTimeFrame)
  const headerRefs = useRef({})
  const userOpened = useRef(false)

  const knownIds = sections?.map(s => s.id)
  const asked = searchParams.get('section')
  // null: every section is closed.
  const active = asked === CLOSED ? null
    : (knownIds ? knownIds.includes(asked) : asked) ? asked : MACRO_DEFAULT_SECTION
  // With all closed on arrival, Rates is still fetched once for the list of sections.
  const fetchId = active || (sections ? null : MACRO_DEFAULT_SECTION)

  const load = useCallback(async id => {
    setLoading(state => ({ ...state, [id]: true }))
    try {
      const res = await pf(`/api/macro-history?section=${encodeURIComponent(id)}`)
      const body = await res.json()
      if (!res.ok || body.error) throw new Error(body.error || `Request failed (${res.status})`)
      setSections(body.sections)
      setBySection(state => ({ ...state, [body.section]: body }))
      setErrors(state => ({ ...state, [id]: null }))
    } catch (e) {
      setErrors(state => ({ ...state, [id]: e.message }))
    } finally {
      setLoading(state => ({ ...state, [id]: false }))
    }
  }, [pf])

  // Fetch a section the first time it is opened.
  useEffect(() => {
    if (!fetchId || bySection[fetchId] || loading[fetchId] || errors[fetchId]) return
    const timer = setTimeout(() => load(fetchId), 0)
    return () => clearTimeout(timer)
  }, [fetchId, bySection, loading, errors, load])

  // After the user opens a section, bring its header up under the app's fixed
  // top bar if it is out of view (closing the old section can leave it above
  // the screen). scrollIntoView scrolls whatever holds the page, a Split View
  // pane included; the header's scroll-margin clears the top bar. An instant
  // jump: smooth scrolling is ignored in some windows.
  useEffect(() => {
    if (!userOpened.current || !active) return
    const header = headerRefs.current[active]
    if (!header) return
    const top = header.getBoundingClientRect().top
    if (top < 120 || top > window.innerHeight * 0.6) header.scrollIntoView({ block: 'start' })
  }, [active])

  // Clicking the open section closes it; clicking another opens that one instead.
  const toggle = id => {
    const target = id === active ? CLOSED : id
    userOpened.current = target !== CLOSED
    setSearchParams(params => {
      const next = new URLSearchParams(params)
      if (target === MACRO_DEFAULT_SECTION) next.delete('section')
      else next.set('section', target)
      return next
    }, { replace: true })
  }

  const changeFrame = id => {
    const frame = timeFrameById(id).id
    setFrameId(frame)
    writeMacroTimeFrame(frame)
  }

  return (
    <div className="page mh-page">
      <div className="mh-top">
        <div>
          <div className="mh-links">
            <NavLink to="/market-snapshot">← Market Snapshot</NavLink>
            <NavLink to="/macro-dashboard">Macro Regime Dashboard →</NavLink>
          </div>
          <h1>Macro History</h1>
          <p className="mh-dim">
            The long view of interest rates, credit, inflation, the economy, liquidity and financial conditions.
            Open one section at a time; click an open section&apos;s title to close it.
          </p>
        </div>
        <div className="mh-legend" aria-label="Average lines">
          {AVERAGES.map(avg => (
            <span key={avg.years} style={{ color: avg.color }}>╌ {avg.label}</span>
          ))}
        </div>
      </div>

      {!sections && (
        errors[fetchId]
          ? <SectionBody data={null} error={errors[fetchId]} onRetry={() => setErrors(state => ({ ...state, [fetchId]: null }))} />
          : <div className="mh-dim mh-loading" aria-busy="true"><span className="spinner" /> Loading from FRED…</div>
      )}

      {sections?.map(section => {
        const isOpen = section.id === active
        const bodyId = `mh-section-${section.id}`
        return (
          <section key={section.id} className={`mh-section${isOpen ? ' open' : ''}`}>
            <h2 ref={el => { headerRefs.current[section.id] = el }}>
              <button
                type="button"
                className="mh-section-toggle"
                aria-expanded={isOpen}
                aria-controls={bodyId}
                onClick={() => toggle(section.id)}
              >
                <span className="mh-caret" aria-hidden="true">{isOpen ? '▾' : '▸'}</span>
                {section.label}
                <span className="mh-count">{section.count} {section.count === 1 ? 'chart' : 'charts'}</span>
              </button>
            </h2>
            {isOpen && (
              <div id={bodyId} className="mh-section-body">
                <SectionBody
                  data={bySection[section.id]}
                  loading={loading[section.id]}
                  error={errors[section.id]}
                  frameId={frameId}
                  onFrameChange={changeFrame}
                  onRetry={() => setErrors(state => ({ ...state, [section.id]: null }))}
                />
              </div>
            )}
          </section>
        )
      })}

      {sections && (
        <p className="mh-footnote mh-dim">
          From FRED (St. Louis Fed). Each chart shows monthly averages with the latest reading as its last point;
          the range, 1-year change and averages use the full history. Some series are short by nature: the Fed balance
          sheet starts in 2002 and FRED publishes only the last few years of the credit spreads. Data is refreshed
          from FRED at most twice a day; Treasury yields there usually run a day or two behind.
        </p>
      )}
    </div>
  )
}
