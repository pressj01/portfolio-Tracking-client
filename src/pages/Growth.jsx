import React, { useState, useEffect, useRef } from 'react'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { useTheme } from '../context/ThemeContext'
import { chartTheme, hoverLastPoint } from '../utils/chartTheme'
import { formatMoneyWhole } from '../utils/money'
import { signedPercent } from '../utils/signedPercent'
import {
  MIN_PERFORMANCE_DATE,
  PERFORMANCE_PERIODS,
  PERFORMANCE_RANGE_NOTE,
  HOLDINGS_LIFETIME_MATCH_NOTE,
  GRADE_LIFETIME_CARD_NOTE,
  TRACKER_SCOPE_NOTE,
  OPEN_LOT_SCOPE_NOTE,
  COST_BASIS_SCOPE_NOTE,
  addCustomRangeParams,
  customRangeError,
  isLifetimePerformancePeriod,
  formatAccountingCoverage,
  formatCoverageShortfall,
  isCoverageMaterial,
  formatPerformanceChartRange,
  formatPerformanceRange,
  readSharedPerformanceRange,
  todayInputValue,
} from '../utils/performancePeriods'
import useSharedPerformanceRange from '../utils/useSharedPerformanceRange'
import usePerformancePeriodAvailability from '../utils/usePerformancePeriodAvailability'
import {
  fetchHoldingsJson,
  lifetimeGrowthPayload,
} from '../utils/lifetimePerformance'
import GradePeriodHelp from '../components/GradePeriodHelp'
import { gradingSettingsQuery } from '../utils/gradingPreferences'

function GradeBadge({ grade, large }) {
  if (!grade || grade === 'N/A') return <span className={`grade-badge grade-na ${large ? 'grade-lg' : ''}`}>N/A</span>
  const letter = grade[0]
  const cls = letter === 'A' ? 'grade-a' : letter === 'B' ? 'grade-b' : letter === 'C' ? 'grade-c' : letter === 'D' ? 'grade-d' : 'grade-f'
  return <span className={`grade-badge ${cls} ${large ? 'grade-lg' : ''}`}>{grade}</span>
}

function MetricCard({ label, value, sub, range }) {
  return (
    <div className="summary-card">
      <div className="summary-label">{label}</div>
      <div className="summary-value">{value ?? '—'}</div>
      {sub && <div className="summary-sub">{sub}</div>}
      {range && <div className="summary-sub">Range: {range}</div>}
    </div>
  )
}

const fmtPct = v => v != null ? `${Number(v).toFixed(2)}%` : '—'
const fmtInt = v => formatMoneyWhole(v)
const fmtSignedPct = v => v != null ? `${v >= 0 ? '+' : ''}${Number(v).toFixed(2)}%` : '—'

// Both index charts are normalized to 100 at the start of the period, so the
// benchmark's return over the window is simply its last plotted value minus 100.
// That keeps the tile and the line it summarizes in exact agreement.
function lastIndexReturn(series) {
  const values = series?.values
  if (!Array.isArray(values)) return null
  for (let i = values.length - 1; i >= 0; i--) {
    const v = Number(values[i])
    if (values[i] != null && Number.isFinite(v)) return v - 100
  }
  return null
}

// Portfolio return large, benchmark comparison on the sub-line, so neither
// number needs a trip to the chart.
function ReturnCard({ label, value, dollarValue, benchLabel, benchValue, range, sub }) {
  const diff = value != null && benchValue != null ? value - benchValue : null
  const returnValue = dollarValue == null
    ? fmtPct(value)
    : `${fmtInt(dollarValue)} (${fmtPct(value)})`
  const returnTone = dollarValue == null ? value : dollarValue
  return (
    <div className="summary-card">
      <div className="summary-label">{label}</div>
      <div className="summary-value" style={{ color: (returnTone ?? 0) >= 0 ? 'var(--pos)' : 'var(--neg)' }}>
        {returnValue}
      </div>
      {sub && <div className="summary-sub">{sub}</div>}
      {benchLabel && (
        <div className="summary-sub">
          {benchValue != null
            ? <>{benchLabel} {fmtPct(benchValue)} &middot; <span style={{ color: (diff ?? 0) >= 0 ? 'var(--pos)' : 'var(--neg)' }}>{fmtSignedPct(diff)} vs {benchLabel}</span></>
            : `No ${benchLabel} data for this range`}
        </div>
      )}
      {range && <div className="summary-sub">Range: {range}</div>}
    </div>
  )
}

export default function Growth({ embedded = false }) {
  const pf = useProfileFetch()
  const periodUnavailable = usePerformancePeriodAvailability()
  const { selection } = useProfile()
  const { isDark } = useTheme()
  const [initialCustomDates] = useState(() => readSharedPerformanceRange())
  const [period, setPeriod] = useState(initialCustomDates.period)
  const [customStart, setCustomStart] = useState(initialCustomDates.start)
  const [customEnd, setCustomEnd] = useState(initialCustomDates.end)
  const [benchmark, setBenchmark] = useState('SPY')
  const [benchInput, setBenchInput] = useState('SPY')
  const [categories, setCategories] = useState([])
  const [subcategories, setSubcategories] = useState([])
  const [catOpen, setCatOpen] = useState(false)
  const catRef = useRef(null)
  // Chart containers are reached through refs, never by id: Split View can
  // mount this page in both panes, and an id lookup returns the other pane's
  // element, so one portfolio's chart would draw over the other's.
  const priceChartRef = useRef(null)
  const totalChartRef = useRef(null)
  const barChartRef = useRef(null)
  const treemapRef = useRef(null)

  useEffect(() => {
    const handler = (e) => { if (catRef.current && !catRef.current.contains(e.target)) setCatOpen(false) }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useSharedPerformanceRange(period, customStart, customEnd, (next) => {
    setPeriod(next.period)
    setCustomStart(next.start)
    setCustomEnd(next.end)
  })

  const rangeError = customRangeError(period, customStart, customEnd)
  const cardRange = data
    ? formatPerformanceRange(data.actual_start_date, data.actual_end_date)
    : ''

  useEffect(() => {
    if (rangeError) {
      setData(null)
      setLoading(false)
      setError(rangeError)
      return undefined
    }
    const controller = new AbortController()
    let active = true

    setLoading(true)
    setError(null)
    if (isLifetimePerformancePeriod(period)) {
      Promise.all([
        fetchHoldingsJson(pf, { categories, subcategories }),
        pf('/api/total-return/summary?period=all').then(async response => {
          const payload = await response.json().catch(() => ({}))
          if (!response.ok) throw new Error(payload.error || `Request failed (${response.status})`)
          return payload
        }),
      ])
        .then(([rows, metadata]) => {
          if (active) setData(lifetimeGrowthPayload(rows, metadata.categories))
        })
        .catch(e => {
          if (!active) return
          setData(null)
          setError(e.message)
        })
        .finally(() => { if (active) setLoading(false) })
      return () => { active = false }
    }
    const params = new URLSearchParams({ period, benchmark })
    addCustomRangeParams(params, period, customStart, customEnd)
    if (categories.length) params.set('category', categories.join(','))
    if (subcategories.length) params.set('subcategory', subcategories.join(','))
    params.set('grading_settings', gradingSettingsQuery())
    pf(`/api/growth/data?${params}`, { signal: controller.signal })
      .then(async r => {
        const d = await r.json().catch(() => ({}))
        if (!r.ok) {
          throw new Error(d.detail || d.error || `Request failed (${r.status})`)
        }
        return d
      })
      .then(d => {
        if (!active) return
        if (d.error) throw new Error(d.error)
        setData(d)
      })
      .catch(e => {
        if (!active || e.name === 'AbortError') return
        setData(null)
        setError(e.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [period, customStart, customEnd, rangeError, benchmark, categories, subcategories, selection, pf])

  useEffect(() => {
    if (!data || !window.Plotly || !data.portfolio_price?.dates?.length) return
    const Plotly = window.Plotly
    const ct = chartTheme(isDark)
    const chartRange = formatPerformanceChartRange(
      data.requested_start_date,
      data.requested_end_date,
      data.actual_start_date,
      data.actual_end_date,
    )
    const withChartRange = title => chartRange ? `${title}<br><sup>${chartRange}</sup>` : title
    const layoutBase = {
      template: ct.template,
      paper_bgcolor: ct.paper,
      plot_bgcolor: ct.plot,
      font: { color: ct.font },
      hoverlabel: {
        bgcolor: ct.surface,
        bordercolor: ct.grid,
        font: { color: ct.title },
      },
    }
    const drawn = []
    // The two index charts open with their unified hover box pinned to the last
    // date so the latest values read without a mouse. Guarded because the plot
    // is purged on cleanup while newPlot's promise may still be in flight.
    let cancelled = false
    const popLastReadout = (el) => { if (!cancelled) hoverLastPoint(el) }

    // ── Price-only chart ──
    const priceEl = priceChartRef.current
    if (priceEl) {
      drawn.push(priceEl)
      const traces = [
        { x: data.portfolio_price.dates, y: data.portfolio_price.values, name: 'Portfolio', line: { color: '#7ecfff', width: 2 }, hovertemplate: '%{y:.1f}<extra>Portfolio</extra>' },
      ]
      if (data.benchmark_price.dates.length) {
        traces.push({ x: data.benchmark_price.dates, y: data.benchmark_price.values, name: data.benchmark_ticker, line: { color: '#ff9800', width: 2, dash: 'dot' }, hovertemplate: '%{y:.1f}<extra>' + data.benchmark_ticker + '</extra>' })
      }
      Plotly.newPlot(priceEl, traces, {
        ...layoutBase, height: 380,
        title: { text: withChartRange('Transaction-Aware Price Return Index'), font: { size: 14, color: ct.title } },
        margin: { l: 50, r: 20, t: 70, b: 40 },
        hovermode: 'x unified',
        legend: { orientation: 'h', y: -0.15, xanchor: 'center', x: 0.5, font: { size: 11 } },
        xaxis: { gridcolor: ct.grid, zerolinecolor: ct.zeroline },
        yaxis: { gridcolor: ct.grid, zerolinecolor: ct.zeroline, title: 'Indexed (100)' },
      }, { responsive: true }).then(() => popLastReadout(priceEl))
    }

    // ── Total return chart ──
    const totalEl = totalChartRef.current
    if (totalEl) {
      drawn.push(totalEl)
      const traces = [
        { x: data.portfolio_total.dates, y: data.portfolio_total.values, name: 'Portfolio', line: { color: '#4dff91', width: 2 }, hovertemplate: '%{y:.1f}<extra>Portfolio</extra>' },
      ]
      if (data.benchmark_total.dates.length) {
        traces.push({ x: data.benchmark_total.dates, y: data.benchmark_total.values, name: data.benchmark_ticker, line: { color: '#ff9800', width: 2, dash: 'dot' }, hovertemplate: '%{y:.1f}<extra>' + data.benchmark_ticker + '</extra>' })
      }
      Plotly.newPlot(totalEl, traces, {
        ...layoutBase, height: 380,
        title: { text: withChartRange('Transaction-Aware Total Return Index (Dividends Reinvested)'), font: { size: 14, color: ct.title } },
        margin: { l: 50, r: 20, t: 70, b: 40 },
        hovermode: 'x unified',
        legend: { orientation: 'h', y: -0.15, xanchor: 'center', x: 0.5, font: { size: 11 } },
        xaxis: { gridcolor: ct.grid, zerolinecolor: ct.zeroline },
        yaxis: { gridcolor: ct.grid, zerolinecolor: ct.zeroline, title: 'Indexed (100)' },
      }, { responsive: true }).then(() => popLastReadout(totalEl))
    }

    // ── Performance by ticker (grouped horizontal bars) ──
    const barEl = barChartRef.current
    if (barEl && data.ticker_returns.length) {
      drawn.push(barEl)
      const tickers = data.ticker_returns.map(r => r.ticker).reverse()
      const traces = [{
        y: tickers,
        x: data.ticker_returns.map(r => r.return_pct).reverse(),
        name: data.period_label, type: 'bar', orientation: 'h',
        marker: {
          color: data.ticker_returns
            .map(r => (r.return_pct ?? 0) >= 0 ? '#4dff91' : '#ff6b6b')
            .reverse(),
        },
        hovertemplate: `%{x:.1f}%<extra>${data.period_label}</extra>`,
      }]
      Plotly.newPlot(barEl, traces, {
        ...layoutBase,
        title: { text: withChartRange(`Performance by Ticker — ${data.period_label}`), font: { size: 14, color: ct.title } },
        xaxis: { gridcolor: ct.grid, zerolinecolor: ct.zeroline, title: 'Return %', ticksuffix: '%' },
        yaxis: { gridcolor: ct.grid, zerolinecolor: ct.zeroline, automargin: true },
        legend: { orientation: 'h', y: -0.08, xanchor: 'center', x: 0.5, font: { size: 11 } },
        margin: { l: 80, r: 20, t: 70, b: 60 },
        height: Math.max(400, tickers.length * 30 + 120),
      }, { responsive: true })
    }

    // ── Value-weighted performance treemap ──
    const treeEl = treemapRef.current
    const treemapRows = data.treemap || []
    if (treeEl && treemapRows.length) {
      drawn.push(treeEl)
      const returnValues = treemapRows
        .map(row => Number(row.return_pct))
        .filter(value => Number.isFinite(value))
      const colorLimit = Math.max(5, ...returnValues.map(value => Math.abs(value)))
      const labels = ['Portfolio', ...treemapRows.map(row => row.ticker)]
      const parents = ['', ...treemapRows.map(() => 'Portfolio')]
      const values = [
        treemapRows.reduce((sum, row) => sum + (Number(row.market_value) || 0), 0),
        ...treemapRows.map(row => row.market_value),
      ]
      const colors = [
        0,
        ...treemapRows.map(row => {
          const value = Number(row.return_pct)
          return Number.isFinite(value) ? value : 0
        }),
      ]
      // The last entry is the signed return as text: a "%{customdata[3]:+.2f}"
      // hover format prints the raw float in Plotly 3 (see signedPercent).
      const customdata = [
        [null, null, null, null, null],
        ...treemapRows.map(row => [
          row.market_value,
          row.allocation_pct,
          row.quantity,
          row.return_pct,
          signedPercent(row.return_pct),
        ]),
      ]
      const hovertemplate = [
        '<b>Portfolio</b><br>Total tracked value: $%{value:,.2f}<extra></extra>',
        ...treemapRows.map(() => (
          '<b>%{label}</b><br>' +
          'Total return: %{customdata[4]}<br>' +
          'Allocation: %{customdata[1]:.2f}%<br>' +
          'Market value: $%{customdata[0]:,.2f}<br>' +
          'Shares: %{customdata[2]:,.4f}<extra></extra>'
        )),
      ]
      const displayText = [
        '',
        ...treemapRows.map(row => {
          const value = Number(row.return_pct)
          return Number.isFinite(value) ? `${value >= 0 ? '+' : ''}${value.toFixed(1)}%` : 'No return'
        }),
      ]

      Plotly.newPlot(treeEl, [{
        type: 'treemap',
        labels,
        parents,
        values,
        branchvalues: 'total',
        sort: true,
        text: displayText,
        textinfo: 'label+text',
        textfont: { color: isDark ? '#ffffff' : ct.title, size: 14 },
        customdata,
        hovertemplate,
        marker: {
          colors,
          cmin: -colorLimit,
          cmax: colorLimit,
          cmid: 0,
          colorscale: [
            [0, '#c85c50'],
            [0.35, '#87514f'],
            [0.5, ct.plot],
            [0.65, '#467467'],
            [1, '#4fae78'],
          ],
          line: { color: ct.paper, width: 2 },
          colorbar: {
            title: 'Return',
            ticksuffix: '%',
            len: 0.72,
            thickness: 12,
            outlinewidth: 0,
          },
        },
        pathbar: { visible: false },
      }], {
        ...layoutBase,
        showlegend: false,
        title: { text: withChartRange('Portfolio Growth Map'), font: { size: 14, color: ct.title } },
        margin: { l: 0, r: 70, t: 52, b: 0 },
        height: Math.min(720, Math.max(460, 360 + treemapRows.length * 8)),
        uniformtext: { minsize: 11, mode: 'hide' },
      }, { responsive: true, displayModeBar: false })
    }

    return () => {
      cancelled = true
      // Purge the elements this effect drew into. Looking them up again here
      // finds nothing once the page has unmounted — or finds the other pane's.
      drawn.forEach(el => Plotly.purge(el))
    }
  }, [data, isDark])

  const handleBenchGo = () => {
    const val = benchInput.trim().toUpperCase()
    if (val && val !== benchmark) setBenchmark(val)
  }

  return (
    <div className="page dashboard">
      {!embedded && <h1 style={{ marginBottom: '1rem' }}>Growth — Vs market</h1>}

      {/* Filters */}
      <div className="growth-filters">
        {/* Category filter — only show when categories are defined */}
        {(data?.categories?.length > 0) && (
          <div className="growth-filter-group" style={{ position: 'relative' }} ref={catRef}>
            <label>Categories</label>
            <button
              className="btn btn-secondary"
              style={{ padding: '0.4rem 0.75rem', fontSize: '0.85rem', minWidth: '140px', textAlign: 'left' }}
              onClick={() => setCatOpen(o => !o)}
            >
              {categories.length === 0 && subcategories.length === 0
                ? 'All Holdings'
                : `${categories.length + subcategories.length} selected`}
              <span style={{ float: 'right', marginLeft: '0.5rem' }}>{catOpen ? '\u25B4' : '\u25BE'}</span>
            </button>
            {catOpen && (
              <div className="growth-cat-dropdown">
                <label className="growth-cat-option" style={{ borderBottom: '1px solid var(--border)', paddingBottom: '0.4rem', marginBottom: '0.2rem' }}>
                  <input
                    type="checkbox"
                    checked={categories.length === 0 && subcategories.length === 0}
                    onChange={() => { setCategories([]); setSubcategories([]) }}
                  />
                  <span>All Holdings</span>
                </label>
                {data.categories.map(c => {
                  const catChecked = categories.includes(String(c.id))
                  const subs = c.subcategories || []
                  return (
                    <React.Fragment key={c.id}>
                      <label className="growth-cat-option">
                        <input
                          type="checkbox"
                          checked={catChecked}
                          onChange={e => {
                            if (e.target.checked) {
                              // Selecting the whole category supersedes any of its
                              // sub-category selections, so clear those.
                              const subIds = subs.map(s => String(s.id))
                              setCategories(prev => [...prev, String(c.id)])
                              setSubcategories(prev => prev.filter(id => !subIds.includes(id)))
                            } else {
                              setCategories(prev => prev.filter(id => id !== String(c.id)))
                            }
                          }}
                        />
                        <span>{c.name}</span>
                      </label>
                      {subs.map(s => (
                        <label
                          key={s.id}
                          className="growth-cat-option"
                          style={{ paddingLeft: `${1.4 + (Number(s.depth) || 0) * 1.1}rem`, opacity: catChecked ? 0.5 : 1 }}
                        >
                          <input
                            type="checkbox"
                            disabled={catChecked}
                            checked={catChecked || subcategories.includes(String(s.id))}
                            onChange={e => {
                              if (e.target.checked) {
                                setSubcategories(prev => [...prev, String(s.id)])
                              } else {
                                setSubcategories(prev => prev.filter(id => id !== String(s.id)))
                              }
                            }}
                          />
                          <span>{s.name}</span>
                        </label>
                      ))}
                    </React.Fragment>
                  )
                })}
              </div>
            )}
          </div>
        )}
        <div className="growth-filter-group">
          <label>Benchmark</label>
          <div style={{ display: 'flex', gap: '0.3rem' }}>
            <input
              value={benchInput}
              onChange={e => setBenchInput(e.target.value.toUpperCase())}
              onKeyDown={e => e.key === 'Enter' && handleBenchGo()}
              style={{ width: '80px' }}
            />
            <button className="btn btn-primary" style={{ padding: '0.3rem 0.6rem', fontSize: '0.8rem' }} onClick={handleBenchGo}>Go</button>
          </div>
        </div>
        <div className="growth-filter-group">
          <label>Shared Performance Date Range</label>
          <div className="tabs" style={{ marginBottom: 0, borderBottom: 'none', flexWrap: 'wrap' }}>
            {PERFORMANCE_PERIODS.map(option => (
              <button
                key={option.key}
                className={`tab${period === option.key ? ' active' : ''}`}
                onClick={() => setPeriod(option.key)}
                style={{ padding: '0.3rem 0.8rem', fontSize: '0.85rem' }}
                disabled={Boolean(periodUnavailable(option.key))}
                title={periodUnavailable(option.key) || option.hint}
              >
                {option.label}
              </button>
            ))}
          </div>
          <p className="tr-note perf-range-note">{PERFORMANCE_RANGE_NOTE}</p>
          {isLifetimePerformancePeriod(period) && (
            <>
              <div className="alert alert-info" style={{ marginTop: '0.65rem' }}>
                <strong>Open G/L reconciliation:</strong> {HOLDINGS_LIFETIME_MATCH_NOTE}
              </div>
              <div className="alert alert-info" style={{ marginTop: '0.65rem' }}>
                <strong>Open G/L does not have graphs associated with it.</strong>{' '}
                Open G/L is cost-basis G/L, not a daily price series, so Portfolio Grade, Sharpe,
                and Sortino also stay blank. Pick YTD, 1M, 1Y, 5Y, All, or Custom to graph and
                grade that market window.
              </div>
            </>
          )}
        </div>
        {period === 'custom' && (
          <div className="g2-custom-range" role="group" aria-label="Custom date range">
            <label>
              <span>Start date</span>
              <input
                type="date"
                value={customStart}
                min={MIN_PERFORMANCE_DATE}
                max={customEnd || todayInputValue()}
                onChange={e => setCustomStart(e.target.value)}
              />
            </label>
            <label>
              <span>End date</span>
              <input
                type="date"
                value={customEnd}
                min={customStart || MIN_PERFORMANCE_DATE}
                max={todayInputValue()}
                onChange={e => setCustomEnd(e.target.value)}
              />
            </label>
          </div>
        )}
      </div>

      <details className="growth-help">
        <summary>How to read the charts, metric bubbles, and filters</summary>
        <div className="growth-help-intro">
          <strong>What this tab measures:</strong> Vs market compares the selected
          holdings with one benchmark over one effective market-data window. The two index charts
          start at 100, so their ending value is a percentage return rather than a dollar balance.
          The cards, ticker bars, and growth map are recalculated from the same selected scope and date
          range whenever a filter changes. A ticker that was sold out and later re-bought is measured
          from the current open lot — the same lot Gains &amp; Losses uses — not from the first-ever buy.
        </div>

        <div className="growth-help-grid">
          <section className="growth-help-section">
            <h3>Filters and controls</h3>

            <h4>Categories</h4>
            <p>
              This is a holdings-scope filter. <strong>All Holdings</strong> includes every positive
              holding in the active account or account group. Choosing one or more top-level
              categories includes all tickers assigned to those categories. Choosing only a
              sub-category includes the tickers assigned to that sub-category.
            </p>
            <p>
              Category and sub-category choices are combined with <strong>OR</strong>: a ticker is
              included when it belongs to any selected choice. Selecting a whole category takes
              precedence over its sub-categories; those sub-category checkboxes become dimmed and
              do not create a second or narrower filter. The category button changes from
              <strong> All Holdings</strong> to the number selected. This filter affects the
              portfolio lines, both return cards, the risk cards, every ticker bar, and every growth-map
              row. It is shown only when categories exist for the selected account.
            </p>

            <h4>Benchmark</h4>
            <p>
              The benchmark defaults to <strong>SPY</strong>. Type a market ticker, then press
              <strong> Enter</strong> or click <strong>Go</strong> to fetch it. The benchmark is
              plotted as the dotted orange line on both index charts, and its return is shown beside
              the portfolio return cards. Its own Sharpe and Sortino values appear in the last two
              metric bubbles. Changing the benchmark does not change the portfolio return; it
              changes the comparison series, comparison difference, and benchmark risk statistics.
            </p>
            <p>
              If the entered ticker has no usable history in the selected window, the portfolio can
              still load, but the orange line and benchmark comparison values may be absent. The
              ticker is not a portfolio holding filter and does not appear in the per-ticker bars.
            </p>

            <h4>Shared Performance Date Range</h4>
            <p>
              The preset buttons are <strong>1D, 7D, 1M, 3M, 6M, YTD, 1Y, 5Y, All, Life</strong>, and
              <strong> Custom</strong>. Presets except Life end at the most recent available market close.
              <strong> 1D</strong> uses the last two trading sessions, so weekends and holidays do
              not become fake data points. The month and year presets use calendar dates, then use
              the close on or before the requested start when that date is not a trading day.
              <strong> YTD</strong> starts from the close on or before January 1.
              <strong> Life</strong> is Holdings cost-basis G/L, not a market window.
            </p>
            <p>
              <strong>All</strong> starts with the portfolio&apos;s own first recorded trade, purchase,
              or import. It never uses a benchmark&apos;s older history to imply that the portfolio was
              invested before it existed. The selected range is remembered across the other tracking
              screens that use the shared performance range. The page prints the requested range and,
              when necessary, the actual market-observation range so you can see any adjustment.
            </p>
            <GradePeriodHelp />

            <h4>Custom dates</h4>
            <p>
              Custom <strong>Start date</strong> and <strong>End date</strong> are inclusive calendar
              dates. Start must be on or before End, both dates must be complete, and End cannot be
              in the future. Returns still use the last market close on or before the start, so a
              weekend start can include the prior Friday close as its baseline. An invalid custom
              range stops the request and shows an error instead of silently changing the dates.
            </p>
          </section>

          <section className="growth-help-section">
            <h3>Metric bubbles / summary cards</h3>
            <p>
              These cards summarize the selected holdings and date window. They are not independent
              filters. A card can show an em dash when the window is too short, a ticker lacks enough
              history, or the required market data is unavailable.
            </p>
            <ul>
              <li>
                <strong>Portfolio Grade:</strong> an overall A+ through F grade with its numeric
                score. It is a composite view of risk-adjusted behavior, drawdown, downside capture,
                and diversification—not a simple ranking of the largest percentage return. It is
                calculated from adjusted prices and the current-value weighting of the selected
                holdings, so a concentrated position can affect the result more than a small one.
                Open G/L does not have a grade — it is cost-basis G/L, so this card stays blank.
              </li>
              <li>
                <strong>Tracker Total Return %:</strong> the portfolio&apos;s transaction-aware,
                dividend-reinvested return. The final portfolio index value minus 100 is this card&apos;s
                percentage. Buys and sells change the portfolio weights after the transaction; they
                are cash-flow events, not gains or losses. Positions fully closed during the range
                remain part of this tracker history. The smaller comparison text shows the
                benchmark return and the portfolio&apos;s difference versus it.
              </li>
              <li>
                <strong>Tracker Price Return %:</strong> the transaction-aware portfolio measurement
                using market-price movement only. It includes positions fully closed during the range
                and matches the Tracker Price Return cards on Total Return and Gains &amp; Losses.
                Dividends are excluded.
                Comparing this card with Tracker Total Return % indicates how much reinvested
                distributions contributed during the window.
              </li>
              <li>
                <strong>Open Lots Price Return:</strong> the same selected-period calculation restricted
                to positions still held now. It excludes fully closed positions and matches the Open Lots
                Price Return shown on Total Return, Dashboard, and Gains &amp; Losses. Choose <strong>Open G/L</strong>
                when comparing current value with the cost basis of shares still held.
              </li>
              <li>
                <strong>Open Lots Total Return %:</strong> the dividend-reinvested return for those same
                currently held positions. It matches the open-lots card and table footer on Total Return.
              </li>
              <li>
                <strong>Portfolio Sharpe:</strong> excess return per unit of total volatility,
                using a risk-free-rate assumption. Higher generally means more return for the risk
                taken, but it can be unstable in short windows and is not a prediction of future
                performance.
              </li>
              <li>
                <strong>Portfolio Sortino:</strong> excess return per unit of downside volatility.
                Unlike Sharpe, it does not penalize upside movement as risk, so it focuses on how
                efficiently the portfolio avoided harmful variation.
              </li>
              <li>
                <strong>Benchmark Sharpe / Sortino:</strong> the same two risk measures for the
                ticker entered in the Benchmark filter, calculated over the same effective window.
                They make the risk-adjusted comparison apples-to-apples with the portfolio cards.
              </li>
            </ul>
            <p className="growth-help-note">
              Every card shows the effective date range used. A later first purchase, missing quote
              history, or a non-trading start can make that effective range narrower than the
              requested preset without changing the meaning of the result.
            </p>
          </section>
        </div>

        <div className="growth-help-grid growth-help-grid-charts">
          <section className="growth-help-section">
            <h3>Transaction-Aware Price Return Index</h3>
            <p>
              This line chart answers: <em>How did the market prices of the holdings I actually
              owned change?</em> The portfolio is the solid cyan line and the benchmark is the
              dotted orange line. Both are normalized to 100 at the start of their plotted window.
              A portfolio ending at 115 represents approximately a 15% price return; it does not
              mean the account is worth $115 or that $15 was deposited.
            </p>
            <p>
              The calculation replays dated buys and sells. A transaction changes which shares and
              weights contribute after that date, but the transaction itself is not counted as
              performance. Dividends and other distributions are deliberately left out, which is
              why this line can finish below the total-return line for an income-producing portfolio.
            </p>
          </section>

          <section className="growth-help-section">
            <h3>Transaction-Aware Total Return Index</h3>
            <p>
              This chart uses the same 100 starting point and line comparison, but includes
              distributions reinvested into the return calculation. The portfolio is the solid
              green line and the benchmark remains dotted orange. The ending index minus 100 is the
              Tracker Total Return % bubble above it.
            </p>
            <p>
              The gap between the total-return and price-return charts is a practical view of the
              contribution from dividends and other distributions. For a fair comparison, read the
              portfolio and benchmark at the same date and remember that each series is normalized
              independently.
            </p>
          </section>

          <section className="growth-help-section">
            <h3>Performance by Ticker</h3>
            <p>
              This horizontal bar chart ranks each included holding by its transaction-aware total
              return over the selected period. It uses the same return concept as Tracker Total
              Return %, not price return alone. Green bars are positive and red bars are negative;
              the longer the bar extends from the zero line, the larger the percentage move.
            </p>
            <p>
              The bars show contribution by ticker, not dollar profit. A small position can have a
              high percentage bar without driving much account-level change, while a large position
              with a modest bar may matter more to the portfolio. The Category filter changes which
              tickers appear; the Benchmark filter does not add a benchmark bar.
            </p>
          </section>

          <section className="growth-help-section">
            <h3>Portfolio Growth Map</h3>
            <p>
              This treemap shows every included holding at once. Tile area is the holding&apos;s current
              tracked market value, so larger positions receive more visual weight. Tile color is
              that ticker&apos;s transaction-aware total return for the selected period: red is negative,
              the midpoint is near zero, and green is positive. The label includes a rounded return
              percentage; hover a tile for allocation, value, and share count.
            </p>
            <p>
              The map makes concentration and performance visible together: a small holding can be
              bright green without driving much of the account, while a large red tile deserves
              attention. To compare a different window, change the shared date range and the bars,
              map, cards, and line
              charts will all refresh together.
            </p>
          </section>
        </div>

        <p className="growth-help-footer">
          <strong>Reading tip:</strong> first check the effective dates printed on the cards and
          chart titles, then use the total-return index for the headline comparison, the price-only
          index to isolate market movement, and the ticker bar/growth map to find which holdings are
          driving the result. Hovering a line opens a shared date readout so the portfolio and
          benchmark can be compared at the same point in time.
        </p>
      </details>

      {loading && <div style={{ textAlign: 'center', padding: '3rem' }}><span className="spinner" /></div>}
      {error && <div className="alert alert-error">{error}</div>}

      {data && !loading && (
        <>
          <p className="tr-note" style={{ marginTop: 0 }}>
            <strong>{data.period_label}:</strong>{' '}
            {formatPerformanceRange(data.actual_start_date, data.actual_end_date)}
            {data.requested_start_date && data.actual_start_date !== data.requested_start_date
              ? ` (requested from ${formatPerformanceRange(data.requested_start_date, data.requested_end_date)})`
              : ''}
            . The period and category filters apply to every metric{isLifetimePerformancePeriod(period) ? '.' : ' and chart below.'}
            {formatAccountingCoverage(data.portfolio_metrics)
              ? ` ${formatAccountingCoverage(data.portfolio_metrics)}`
              : ''}
          </p>
          {isCoverageMaterial(data.portfolio_metrics) && (
            <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
              <strong>&#9888; Partial reading &mdash; not this account&apos;s return.</strong>
              {' '}{formatCoverageShortfall(data.portfolio_metrics)}
              {' '}A whole-portfolio gap usually means the price download was throttled or
              came back incomplete for this range, not that those positions moved.
            </div>
          )}
          <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
            {isLifetimePerformancePeriod(period) ? (
              <>
                <strong>Open-position cost-basis standard:</strong> Open Position G/L and Open Position G/L %
                match Holdings, Dashboard, Gains &amp; Losses, and Total Return when the account and
                category scope match. Open G/L is not a market-return index, so the risk metrics and
                performance charts are intentionally omitted.
              </>
            ) : (
              <>
                <strong>Tracker performance standard:</strong> the portfolio cards, both return indexes, and
                ticker bars use the same transaction-aware calculation as the Total Return Dashboard. With
                the same account, date range, and holdings scope, <strong>Total Return %</strong> here matches
                Total Return and the Dollars tab&apos;s <strong>Tracker Total Return %</strong> after the close.
                Separately read live quotes can differ intraday. Buys and sells
                change portfolio weights; they are not counted as gains or losses. The index starts at 100,
                so its final value minus 100 is the displayed return percentage.
                {' '}The selected range is remembered across Dashboard, Growth, Total Return, Gains &amp; Losses, and Holdings.
              </>
            )}
          </div>
          {/* Metrics strip */}
          <div className="summary-strip" style={{ marginBottom: '1rem' }}>
            <div className="summary-card summary-card-grade">
              <div className="summary-label">Portfolio Grade</div>
              <div className="summary-value">
                {data.grade?.overall ? <GradeBadge grade={data.grade.overall} large /> : '—'}
              </div>
              {isLifetimePerformancePeriod(period) ? (
                <div className="summary-sub">{GRADE_LIFETIME_CARD_NOTE}</div>
              ) : data.grade?.score != null ? (
                <div className="summary-sub">Score: {data.grade.score}</div>
              ) : null}
              {cardRange && <div className="summary-sub">Range: {cardRange}</div>}
            </div>
            {/* Tracker Price Return, Tracker Price Return % and Tracker Total Return % appear in
                this order on the Total Return Dashboard too, so the two screens
                can be read side by side without hunting for the matching card.
                The dollar figure comes from the same builder over the same
                series as that screen's, so it can be checked directly rather
                than by converting a percentage back into money. */}
            <MetricCard
              label={isLifetimePerformancePeriod(period) ? 'Open Position G/L' : 'Tracker Price Return'}
              value={<span style={{ color: (data.portfolio_metrics?.price_return_dollar || 0) >= 0 ? 'var(--pos)' : 'var(--neg)' }}>{fmtInt(data.portfolio_metrics?.price_return_dollar)}</span>}
              sub={isLifetimePerformancePeriod(period) ? COST_BASIS_SCOPE_NOTE : `${TRACKER_SCOPE_NOTE} Market price only; dividends excluded.`}
              range={cardRange}
            />
            <ReturnCard
              label={isLifetimePerformancePeriod(period) ? 'Open Position G/L %' : 'Tracker Price Return %'}
              value={data.portfolio_metrics?.price_return_pct}
              benchLabel={data.benchmark_ticker}
              benchValue={lastIndexReturn(data.benchmark_price)}
              sub={isLifetimePerformancePeriod(period) ? COST_BASIS_SCOPE_NOTE : 'Includes positions fully closed during this range'}
              range={cardRange}
            />
            {!isLifetimePerformancePeriod(period) && (
              <MetricCard
                label="Open Lots Price Return"
                value={<span style={{ color: (data.open_position_metrics?.price_return_dollar || 0) >= 0 ? 'var(--pos)' : 'var(--neg)' }}>{fmtInt(data.open_position_metrics?.price_return_dollar)}</span>}
                sub={`${OPEN_LOT_SCOPE_NOTE} Market price only; dividends excluded.`}
                range={cardRange}
              />
            )}
            {!isLifetimePerformancePeriod(period) && (
              <MetricCard
                label="Open Lots Price Return %"
                value={<span style={{ color: (data.open_position_metrics?.price_return_pct || 0) >= 0 ? 'var(--pos)' : 'var(--neg)' }}>{fmtPct(data.open_position_metrics?.price_return_pct)}</span>}
                sub="Fully closed positions excluded · Same open-position calculation as Total Return, Dashboard, and Gains & Losses"
                range={cardRange}
              />
            )}
            {!isLifetimePerformancePeriod(period) && (
              <MetricCard
                label="Open Lots Total Return %"
                value={<span style={{ color: (data.open_position_metrics?.total_return_pct || 0) >= 0 ? 'var(--pos)' : 'var(--neg)' }}>{fmtPct(data.open_position_metrics?.total_return_pct)}</span>}
                sub={`Fully closed positions excluded · Same open-position calculation as Total Return, Dashboard, and Gains & Losses${data.open_position_metrics?.distribution_source ? ` · Distributions: ${data.open_position_metrics.distribution_source}` : ''}`}
                range={cardRange}
              />
            )}
            <ReturnCard
              label={isLifetimePerformancePeriod(period) ? 'Lifetime Total G/L' : 'Tracker Total Return %'}
              value={data.portfolio_metrics?.total_return_pct}
              dollarValue={isLifetimePerformancePeriod(period) ? data.portfolio_metrics?.total_return_dollar : null}
              benchLabel={data.benchmark_ticker}
              benchValue={lastIndexReturn(data.benchmark_total)}
              sub={isLifetimePerformancePeriod(period)
                ? 'Price gain/loss plus lifetime distributions paid'
                : `Includes positions fully closed during this range${data.portfolio_metrics?.distribution_source ? ` · Distributions: ${data.portfolio_metrics.distribution_source}` : ''}`}
              range={cardRange}
            />
            {!isLifetimePerformancePeriod(period) && (
              <>
                <MetricCard label="Portfolio Sharpe" value={data.grade?.sharpe} range={cardRange} />
                <MetricCard label="Portfolio Sortino" value={data.grade?.sortino} range={cardRange} />
                <MetricCard label={`${data.benchmark_ticker} Sharpe`} value={data.benchmark_metrics?.sharpe} range={cardRange} />
                <MetricCard label={`${data.benchmark_ticker} Sortino`} value={data.benchmark_metrics?.sortino} range={cardRange} />
              </>
            )}
          </div>

          {/* Each chart in its own block-level container */}
          {!isLifetimePerformancePeriod(period) && (
            <>
              <div className="growth-charts-row">
                <div ref={priceChartRef} className="growth-chart-box" id="growth-price-chart" />
                <div ref={totalChartRef} className="growth-chart-box" id="growth-total-chart" />
              </div>

              <div ref={barChartRef} id="growth-bar-chart" style={{ marginBottom: '1rem' }} />

              <section className="growth-treemap-panel" aria-labelledby="growth-treemap-title">
                <div className="growth-treemap-heading">
                  <div>
                    <h2 id="growth-treemap-title">Portfolio growth map</h2>
                    <p>Tile size shows current portfolio value. Color shows total return for the selected period.</p>
                  </div>
                  <div className="growth-treemap-legend" aria-label="Treemap return colors">
                    <span><i className="growth-treemap-swatch growth-treemap-swatch-loss" /> Loss</span>
                    <span><i className="growth-treemap-swatch growth-treemap-swatch-flat" /> Flat</span>
                    <span><i className="growth-treemap-swatch growth-treemap-swatch-gain" /> Gain</span>
                  </div>
                </div>
                <div ref={treemapRef} id="growth-treemap" className="growth-treemap-chart" />
              </section>
            </>
          )}
        </>
      )}
    </div>
  )
}
