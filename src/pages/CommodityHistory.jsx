// Commodities: prices by market with long-term history
// (backend/commodity_history.py). World Bank monthly prices since 1960 and,
// where a commodity trades as futures, today's futures price.
//
// One section is open at a time; opening another closes it, and clicking the
// open one closes it too (utils/useOpenSection.js). Energy opens first. The
// row of commodity names at the top jumps straight to a card.
import { useCallback, useEffect, useRef, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { useProfileFetch } from '../context/ProfileContext'
import { AVERAGE_LINES, AverageLegend, HistoryChart, TimeFrameBar } from '../components/HistoryChart'
import useOpenSection from '../utils/useOpenSection'
import { readMacroTimeFrame, timeFrameById, writeMacroTimeFrame } from '../utils/macroHistory'
import {
  COMMODITY_DEFAULT_SECTION,
  commodityChartFormat,
  formatAsOf,
  formatCommodityChange,
  formatCommodityPrice,
  formatDailyChange,
  formatVsBase,
} from '../utils/commodityHistory'
import './MacroHistory.css'
import './CommodityHistory.css'

const CHANGE_COLUMNS = [['6m', '6 mo'], ['1y', '1 yr'], ['5y', '5 yr'], ['10y', '10 yr']]

function changeClass(value) {
  if (value == null) return 'ch-flat'
  return value > 0 ? 'ch-up' : value < 0 ? 'ch-down' : 'ch-flat'
}

// "CME futures (COMEX)" -> "CME futures"; "WTI (US)" -> "WTI": short enough for a column title.
function shortLabel(label) {
  return (label || '').replace(/\s*\(.*\)\s*$/, '')
}

function CommodityCard({ commodity, frameId, cardRef }) {
  const { rows, unit } = commodity
  const baseIndex = rows.findIndex(r => r.price != null)
  const chart = commodityChartFormat(unit, commodity.points)
  return (
    <div className="card mh-card" ref={cardRef}>
      <div className="mh-card-head">
        <h3>{commodity.name} <span className="mh-id">{unit}</span></h3>
        {commodity.history_since && <span className="mh-dim">history since {commodity.history_since}</span>}
      </div>

      <div className="ch-table-wrap">
        <table className="ch-table">
          <thead>
            <tr>
              <th>Market</th>
              <th className="n">Price (US$)</th>
              <th className="n" title="Change since the previous close. Futures only: World Bank prices are monthly averages.">1 day</th>
              {CHANGE_COLUMNS.map(([key, label]) => <th key={key} className="n">{label}</th>)}
              {rows.length > 1 && <th className="n">vs {shortLabel(commodity.base_label)}</th>}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={row.label}>
                <td>
                  {row.label}{' '}
                  <span className="mh-dim ch-asof" title={row.source === 'futures' ? `Futures (${row.symbol})` : 'World Bank monthly average'}>
                    {formatAsOf(row.as_of)}
                  </span>
                </td>
                <td className="n"><b>{formatCommodityPrice(row.price)}</b> <span className="mh-dim ch-unit">{unit}</span></td>
                <td className={`n ${changeClass(row.changes?.['1d'])}`}
                  title={row.source === 'futures' ? undefined : 'Monthly average: no daily change'}>{formatDailyChange(row.changes?.['1d'])}</td>
                {CHANGE_COLUMNS.map(([key]) => (
                  <td key={key} className={`n ${changeClass(row.changes?.[key])}`}>{formatCommodityChange(row.changes?.[key])}</td>
                ))}
                {rows.length > 1 && <td className="n">{formatVsBase(row.vs_base, i === baseIndex)}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="mh-averages">
        {AVERAGE_LINES.map(avg => {
          const value = commodity.averages?.[avg.years]
          const vs = value && commodity.latest ? (commodity.latest / value - 1) * 100 : null
          return (
            <span key={avg.years}>
              <span style={{ color: avg.color }}>{avg.label}</span>{' '}
              {value == null
                ? <span className="mh-dim">— (history starts {commodity.history_since})</span>
                : <><b style={{ color: avg.color }}>{formatCommodityPrice(value)}</b> <span className="mh-dim">now</span> <b className={changeClass(vs)}>{formatCommodityChange(vs)}</b></>}
            </span>
          )
        })}
      </div>
      <HistoryChart chartKey={commodity.id} points={commodity.points} averages={commodity.averages} frameId={frameId} axis={chart.axis} hover={chart.hover} />
      {commodity.caption && <p className="mh-dim ch-caption">{commodity.caption}</p>}
    </div>
  )
}

export default function CommodityHistory() {
  const pf = useProfileFetch()
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  const [frameId, setFrameId] = useState(readMacroTimeFrame)
  const [pendingCard, setPendingCard] = useState(null)
  const cardRefs = useRef({})
  const sections = data?.sections
  const { active, toggle, openSection, headerRef } = useOpenSection(COMMODITY_DEFAULT_SECTION, sections?.map(s => s.id))

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const res = await pf('/api/commodity-history')
      const body = await res.json()
      if (!res.ok || body.error) throw new Error(body.error || `Request failed (${res.status})`)
      setData(body)
      setError(null)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [pf])

  useEffect(() => {
    const timer = setTimeout(load, 0)
    return () => clearTimeout(timer)
  }, [load])

  // A name in the jump row: open its section, then bring its card into view once it is drawn.
  useEffect(() => {
    if (!pendingCard || pendingCard.section !== active) return
    const card = cardRefs.current[pendingCard.id]
    if (!card) return
    card.scrollIntoView({ block: 'start' })
    const timer = setTimeout(() => setPendingCard(null), 0)
    return () => clearTimeout(timer)
  }, [pendingCard, active])

  const jumpTo = (sectionId, commodityId) => {
    openSection(sectionId, { scroll: false })
    setPendingCard({ section: sectionId, id: commodityId })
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
            <NavLink to="/macro-history">Macro History →</NavLink>
          </div>
          <h1>Commodities</h1>
          <p className="mh-dim">
            Prices by market with long-term history. Open one section at a time; click an open section&apos;s title to close it.
          </p>
        </div>
        <AverageLegend />
      </div>

      {!data && (error
        ? (
          <div className="alert alert-error">
            Couldn&apos;t load commodity prices: {error}{' '}
            <button type="button" className="btn btn-secondary" onClick={load} disabled={loading}>Try again</button>
          </div>
        )
        : <div className="mh-dim mh-loading" aria-busy="true"><span className="spinner" /> Loading commodity prices…</div>)}

      {data && (
        <>
          <nav className="card ch-jump" aria-label="Jump to a commodity">
            {sections.map(section => (
              <span key={section.id} className="ch-jump-group">
                <span className="mh-dim">{section.label}:</span>
                {section.commodities.map(c => (
                  <button key={c.id} type="button" className="ch-jump-link" onClick={() => jumpTo(section.id, c.id)}>{c.name}</button>
                ))}
              </span>
            ))}
          </nav>

          {data.world_bank_error && <div className="alert alert-warning">{data.world_bank_error}</div>}
          {data.futures_unavailable && (
            <div className="alert alert-warning">Futures prices are unavailable right now, so every row shows the World Bank&apos;s latest monthly price.</div>
          )}

          {sections.map(section => {
            const isOpen = section.id === active
            const bodyId = `ch-section-${section.id}`
            const count = section.commodities.length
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
                    <span className="mh-count">{count} {count === 1 ? 'commodity' : 'commodities'}</span>
                  </button>
                </h2>
                {isOpen && (
                  <div id={bodyId} className="mh-section-body">
                    <TimeFrameBar frameId={frameId} onChange={changeFrame} />
                    <div className="mh-grid">
                      {section.commodities.map(c => (
                        <CommodityCard
                          key={c.id}
                          commodity={c}
                          frameId={frameId}
                          cardRef={el => { cardRefs.current[c.id] = el }}
                        />
                      ))}
                    </div>
                  </div>
                )}
              </section>
            )
          })}

          <p className="mh-footnote mh-dim">
            Monthly prices from the World Bank &quot;Pink Sheet&quot; (since 1960 for most; updated early each month,
            so its latest is last month{data.world_bank_latest_month ? `, now ${formatAsOf(data.world_bank_latest_month)}` : ''}).
            Futures prices from Yahoo: CME (COMEX, NYMEX, CBOT, Kansas City) and ICE contracts, delayed. Each row&apos;s
            changes use its own history: futures their monthly closes, World Bank prices their monthly averages. Charts
            show the World Bank series; for oil, natural gas and precious metals, whose futures track the same
            benchmark, today&apos;s futures price is the last point. Palladium, gasoline, heating oil, cattle and hogs have
            no World Bank price, so their charts show about ten years of the futures&apos; own monthly closes, which is why
            their 20 and 50-year averages are blank. Grains are converted from dollars a metric ton to dollars a bushel,
            and sugar, coffee, cotton, beef and chicken from dollars a kilogram to cents a pound; cattle and hog futures
            are quoted in cents a pound of live or lean weight. Fertilizers, coal, lead and tin are in dollars a metric
            ton, and iron ore in dollars a dry metric ton. &quot;vs&quot; compares each price with the card&apos;s first.
            &quot;1 day&quot; is the change since the previous close and appears only for futures rows; a World Bank
            monthly average has no daily move.
          </p>
        </>
      )}
    </div>
  )
}
