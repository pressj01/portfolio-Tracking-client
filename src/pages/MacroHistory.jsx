// Macro History: the long view of rates, credit, inflation, the economy,
// liquidity and financial conditions, from FRED (backend/macro_history.py).
//
// One section is open at a time; opening another closes it, and clicking the
// open one closes it too (utils/useOpenSection.js). Rates opens first. A
// section's data is fetched the first time it is opened.
import { useCallback, useEffect, useRef, useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { useProfileFetch } from '../context/ProfileContext'
import { AVERAGE_LINES, AverageLegend, HistoryChart, TimeFrameBar } from '../components/HistoryChart'
import MacroComparisonChart from '../components/MacroComparisonChart'
import useOpenSection from '../utils/useOpenSection'
import {
  MACRO_DEFAULT_SECTION,
  comparisonDateRange,
  formatMacroChange,
  formatMacroDate,
  formatMacroValue,
  macroAxisFormat,
  readMacroTimeFrame,
  timeFrameById,
  writeMacroTimeFrame,
} from '../utils/macroHistory'
import './MacroHistory.css'

function yearOf(iso) {
  return iso ? iso.slice(0, 4) : ''
}

function chartFormat(kind) {
  const fmt = macroAxisFormat(kind)
  return { axis: fmt.axis, hover: fmt.hover }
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
        {AVERAGE_LINES.map(avg => {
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
      <HistoryChart chartKey={series.id} points={series.points} averages={series.averages} frameId={frameId} {...chartFormat(series.kind)} />
      <div className="mh-about">
        <div className="mh-about-label">What it is</div>
        <p>{series.about}</p>
      </div>
    </div>
  )
}

function SectionBody({ data, loading, error, frameId, onFrameChange, onRetry }) {
  if (error && !data) {
    return (
      <div className="alert alert-error">
        Couldn&apos;t load this section: {error}{' '}
        <button type="button" className="btn btn-secondary" onClick={onRetry} disabled={loading}>Try again</button>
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
  const range = comparisonDateRange(data.comparisons, frameId)
  const hasStale = [...data.series, ...Object.values(data.comparisons || {}).flat()].some(series => series.stale)
  const comparison = id => <MacroComparisonChart id={id} series={data.comparisons?.[id]} recessions={data.recessions} range={range} />
  const cards = (ids = data.series.map(series => series.id)) => data.series
    .filter(series => ids.includes(series.id))
    .map(series => <SeriesCard key={series.id} series={series} frameId={frameId} />)
  return (
    <>
      <TimeFrameBar frameId={frameId} onChange={onFrameChange} />
      {data.errors?.length > 0 && (
        <div className="alert alert-warning">
          Economic data unavailable for {data.errors.join(', ')}.{' '}
          <button type="button" className="btn btn-secondary" onClick={onRetry} disabled={loading}>Try again</button>
        </div>
      )}
      {hasStale && !data.errors?.length && (
        <div className="alert alert-warning">
          Some charts are showing saved data.{' '}
          <button type="button" className="btn btn-secondary" onClick={onRetry} disabled={loading}>Try again</button>
        </div>
      )}
      {error && <div className="alert alert-error">Couldn&apos;t refresh this section. {error}</div>}
      {loading && <div className="mh-dim">Refreshing…</div>}
      {data.section === 'economy' ? (
        <div className="mh-groups">
          <section><h3>Growth</h3>{comparison('gdp')}<div className="mh-grid">{cards(['INDPRO'])}</div></section>
          <section><h3>Households</h3>{comparison('households')}</section>
          <section><h3>Labor</h3>{comparison('labor')}<div className="mh-grid">{cards(['UNRATE'])}</div></section>
          <section><h3>Housing</h3>{comparison('housing')}</section>
        </div>
      ) : data.section === 'inflation' ? (
        <div className="mh-groups">
          <div className="mh-grid">{cards(['CPIAUCSL'])}</div>
          {comparison('inflation-drivers')}
          <div className="mh-grid">{cards(['PCEPILFE', 'T10YIE'])}</div>
        </div>
      ) : (
        <div className="mh-groups">
          <div className="mh-grid">{cards()}</div>
          {data.section === 'credit' && <section><h3>Bank and Household Credit</h3>{comparison('bank-credit')}</section>}
        </div>
      )}
    </>
  )
}

export default function MacroHistory() {
  const pf = useProfileFetch()
  const { hash } = useLocation()
  const pageRef = useRef(null)
  const [sections, setSections] = useState(null)
  const [bySection, setBySection] = useState({})
  const [loading, setLoading] = useState({})
  const [errors, setErrors] = useState({})
  const [frameId, setFrameId] = useState(readMacroTimeFrame)
  const { active, toggle, headerRef } = useOpenSection(MACRO_DEFAULT_SECTION, sections?.map(s => s.id))
  // With all closed on arrival, Rates is still fetched once for the list of sections.
  const fetchId = active || (sections ? null : MACRO_DEFAULT_SECTION)

  const load = useCallback(async (id, force = false) => {
    setLoading(state => ({ ...state, [id]: true }))
    try {
      const res = await pf(`/api/macro-history?section=${encodeURIComponent(id)}${force ? '&force=1' : ''}`)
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

  const activeData = bySection[active]
  useEffect(() => {
    if (!activeData || !/^#macro-(gdp|households|labor|housing|inflation-drivers|bank-credit)$/.test(hash)) return
    const chart = pageRef.current?.querySelector(hash)
    if (!chart) return
    chart.focus({ preventScroll: true })
    chart.scrollIntoView({ block: 'start' })
  }, [activeData, hash])

  const changeFrame = id => {
    const frame = timeFrameById(id).id
    setFrameId(frame)
    writeMacroTimeFrame(frame)
  }

  return (
    <div className="page mh-page" ref={pageRef}>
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
        <AverageLegend />
      </div>

      {!sections && (
        errors[fetchId]
          ? <SectionBody data={null} error={errors[fetchId]} loading={loading[fetchId]} onRetry={() => load(fetchId, true)} />
          : <div className="mh-dim mh-loading" aria-busy="true"><span className="spinner" /> Loading from FRED…</div>
      )}

      {sections?.map(section => {
        const isOpen = section.id === active
        const bodyId = `mh-section-${section.id}`
        return (
          <section key={section.id} className={`mh-section${isOpen ? ' open' : ''}`}>
            <h2 ref={headerRef(section.id)}>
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
                  onRetry={() => load(section.id, true)}
                />
              </div>
            )}
          </section>
        )
      })}

      {sections && (
        <p className="mh-footnote mh-dim">
          Data comes from FRED and the Bureau of Labor Statistics. Individual series show monthly averages with the latest reading as the last point.
          Comparison charts use the source frequency. The range, one-year change, and historical averages on individual cards use the full history.
          FRED publishes only the last few years of the corporate credit spreads.
        </p>
      )}
    </div>
  )
}
