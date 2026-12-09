import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'
import ThemedPlot from '../components/ThemedPlot'
import DistributionSortHeader from '../components/DistributionSortHeader'
import useTableSort from '../utils/useTableSort'
import { PERIODS, fundDirection, incomeRunRate, payoutSensitivity, periodRange, portfolioSensitivity, regularPayouts, summarizeChanges, summarizeFund } from '../utils/distributionChanges'
import { formatMoney, formatMoneyDelta } from '../utils/money'

const DASH = '—'
const PERIOD_KEY = 'distributions.changes.period'
const THRESHOLD_KEY = 'distributions.changes.threshold'
const VIEW_KEY = 'distributions.changes.view'
const BASIS_KEY = 'distributions.changes.basis'
const MOVE_KEY = 'distributions.changes.priceMove'
const THRESHOLDS = [0, 0.5, 1, 2, 5, 10]
// Plotly cannot read CSS variables; these match --neg and COLORS (actual, reference, estimate, compare) in Distributions.jsx.
const RAISE = '#32b979', CUT = '#ff6b6b', LINE = '#55b9ea', PRICE = '#e4aa45', SPECIAL = '#a275ee'
const plotConfig = { displaylogo: false, responsive: true, modeBarButtonsToRemove: ['lasso2d', 'select2d'] }

const money = v => v == null ? DASH : formatMoney(v)
const money4 = v => v == null ? DASH : formatMoney(v, { digits: 4 })
const impactMoney = v => v == null ? DASH : formatMoneyDelta(v)
const signedPct = v => v == null ? DASH : `${v > 0 ? '+' : ''}${v.toFixed(1)}%`
const tone = v => v == null || v === 0 ? '' : v > 0 ? 'dist-positive' : 'dist-negative'
const shortDate = iso => iso ? new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }) : DASH
const localToday = () => {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
const stored = (key, fallback, valid) => {
  try {
    const value = localStorage.getItem(key)
    return value != null && valid(value) ? value : fallback
  } catch { return fallback }
}
const remember = (key, value) => { try { localStorage.setItem(key, String(value)) } catch { /* storage unavailable */ } }

function changeLabel(change) {
  if (!change) return null
  return <span className={change.direction === 'raised' ? 'dist-positive' : 'dist-negative'}>
    {change.direction === 'raised' ? 'Raised' : 'Cut'} {signedPct(change.pct)} · {money4(change.amount)} on {shortDate(change.date)}
  </span>
}

// One fund's history in words: what a 5% price fall or rise has done to its payout.
function sensitivityText(s, move = 5) {
  const part = (beta, sign, word) => beta == null ? null : `a ${move}% price ${word} came with a ${signedPct(beta * move * sign)} payout`
  const parts = [part(s.down, -1, 'fall'), part(s.up, 1, 'rise')].filter(Boolean)
  return parts.length ? `Over the last 2 years, measured across roughly 3-month spans, ${parts.join(', and ')}.` : 'Not enough history to tell how its payout follows price.'
}

// How much your distribution income has moved with prices, for a price move the user picks.
function SensitivityCard({ sensitivity, move, setMove }) {
  const { down, up, totalIncome } = sensitivity
  const pct = (beta, sign) => beta == null ? null : beta * move * sign
  const dollars = (side, sign) => side.beta == null ? null : side.beta * move * sign / 100 * side.income
  const downPct = pct(down.beta, -1), upPct = pct(up.beta, 1)
  const valid = move > 0 && move <= 50
  return <div className="summary-card dist-metric dist-sensitivity" title="For each fund, every regular payout over the last 2 years is compared with the payout about 3 months earlier, against the price change over the same span; price falls and rises are fitted separately. Funds are weighted by your annual income from them. Uses market price, which for an ETF tracks NAV closely; for a closed-end fund it includes the discount or premium.">
    <div className="summary-label">Payout vs price
      <label className="dist-sensitivity-move">±<input type="number" min="0.5" max="50" step="0.5" value={move} aria-label="Price move, percent" onChange={e => setMove(Number(e.target.value))} />%</label>
    </div>
    <div className="summary-value dist-sensitivity-value">
      <span className="dist-negative" title={`If prices fall ${move}%`}>↓ {valid ? signedPct(downPct) : DASH}</span>
      <span className="dist-positive" title={`If prices rise ${move}%`}>↑ {valid ? signedPct(upPct) : DASH}</span>
    </div>
    <div className="summary-sub">{valid && (down.beta != null || up.beta != null)
      ? <>Income {impactMoney(dollars(down, -1))} if prices fall {move}%, {impactMoney(dollars(up, 1))} if they rise, from 2 years of payout vs price moves in {Math.max(down.funds, up.funds)} funds ({Math.round(Math.max(down.coverage || 0, up.coverage || 0) * 100)}% of {money(totalIncome)} income)</>
      : valid ? 'Not enough payout history to measure' : 'Enter a move between 0.5% and 50%'}</div>
  </div>
}

function Metric({ label, value, sub, color }) {
  return <div className="summary-card dist-metric">
    <div className="summary-label">{label}</div>
    <div className={`summary-value ${color || ''}`}>{value}</div>
    {sub && <div className="summary-sub">{sub}</div>}
  </div>
}

const FUND_COLUMNS = [
  { key: 'ticker', label: 'Fund', type: 'string', text: true },
  { key: 'frequency', label: 'Frequency', type: 'string', text: true },
  { key: 'current', label: 'Current payout', type: 'number', tip: 'The latest regular distribution per share on or before the end of the period (specials excluded).' },
  { key: 'distRate', label: 'Dist. rate', type: 'number', tip: 'Current payout × payments per year: the annual distribution per share at today’s rate.' },
  { key: 'distPct', label: 'Current dist. %', type: 'number', tip: 'Distribution rate ÷ the latest closing price (for a custom period ending earlier, the close before the current payout’s ex-date).' },
  { key: 'currentDate', label: 'Current ex-date', type: 'date' },
  { key: 'latest', label: 'Latest change', type: 'number', text: true, value: r => r.latestChange?.pct ?? null, tip: 'The most recent raise or cut in the period, compared with the regular payout before it.' },
  { key: 'previous', label: 'Previous payout', type: 'number', value: r => r.latestChange?.previousAmount ?? null, tip: 'The regular payout before the latest change.' },
  { key: 'latestDate', label: 'Changed on', type: 'date', value: r => r.latestChange?.date ?? null },
  { key: 'netPct', label: 'Net over period', type: 'number', tip: 'Current payout versus the payout in effect when the period began.' },
  { key: 'yearPct', label: '1-yr change', type: 'number', tip: 'Current payout versus the payout in effect one year earlier, in percent and dollars per share, whatever period is selected.' },
  { key: 'moves', label: 'Raises / cuts', type: 'number', value: r => r.status === 'ok' ? r.raises + r.cuts : null },
  { key: 'incomeImpact', label: 'Income impact / yr', type: 'number', tip: 'Net change per payment × your shares × payments per year, and that as a percent of the fund’s annual income at the start of the period. Held funds only.' },
]

const EVENT_COLUMNS = [
  { key: 'ticker', label: 'Fund', type: 'string', text: true },
  { key: 'pct', label: 'Change', type: 'number', text: true },
  { key: 'amount', label: 'New payout', type: 'number' },
  { key: 'previousAmount', label: 'Previous payout', type: 'number' },
  { key: 'date', label: 'Ex-date', type: 'date' },
  { key: 'impact', label: 'Income impact / yr', type: 'number', tip: 'This change per payment × your shares × payments per year. Held funds only.' },
]

// Daily closes from the Security Research endpoint, cached per ticker and window for this app session.
const priceCache = new Map()
function usePriceHistory(ticker, start, end) {
  const pf = useProfileFetch()
  const key = ticker && start && end ? `${ticker}:${start}:${end}` : null
  const [state, setState] = useState(() => key && priceCache.has(key) ? { key, records: priceCache.get(key) } : null)
  useEffect(() => {
    if (!key || priceCache.has(key)) return undefined
    let stale = false
    pf(`/api/etf-screen/data?ticker=${encodeURIComponent(ticker)}&mode=ohlcv&start=${start}&end=${end}`)
      .then(r => r.json())
      .then(d => {
        const records = (d.records || []).filter(r => r.date && Number(r.close) > 0).map(r => ({ date: String(r.date).slice(0, 10), close: Number(r.close) }))
        priceCache.set(key, records)
        if (!stale) setState({ key, records })
      })
      .catch(e => { if (!stale) setState({ key, error: e.message }) })
    return () => { stale = true }
  }, [pf, key, ticker, start, end])
  if (!key) return { records: [] }
  if (priceCache.has(key)) return { records: priceCache.get(key) }
  return state?.key === key ? state : { loading: true, records: [] }
}

const pctMove = (from, to) => from > 0 && to != null ? (to / from - 1) * 100 : null

// A fund's regular payouts (step line, left axis) against its daily closing
// price (right axis), so a payout cut can be read next to price/NAV erosion.
function PayoutPriceChart({ fund, events, range, height = 260 }) {
  const from = fund.baselineDate && fund.baselineDate < range.start ? fund.baselineDate : range.start
  const payouts = regularPayouts(events).filter(p => p.date <= range.end && p.date >= from)
  const specials = (fund.specials || []).filter(sp => sp.date >= from)
  const prices = usePriceHistory(fund.ticker, from, range.end)
  const changes = new Map(fund.changes.map(c => [c.date, c]))
  const colors = payouts.map(p => changes.get(p.date)?.direction === 'raised' ? RAISE : changes.get(p.date)?.direction === 'cut' ? CUT : LINE)
  const closes = prices.records
  // Carry the payout line to the end of the period so the latest rate shows as a step, not a point.
  const payoutX = payouts.length ? [...payouts.map(p => p.date), range.end] : []
  const payoutY = payouts.length ? [...payouts.map(p => p.amount), payouts.at(-1).amount] : []
  const priceMove = closes.length > 1 ? pctMove(closes[0].close, closes.at(-1).close) : null
  const payoutMove = payouts.length > 1 ? pctMove(payouts[0].amount, payouts.at(-1).amount) : null
  if (!payouts.length) return <p className="dist-note">No regular payouts for {fund.ticker} in this period.</p>
  return <div className="dist-change-chart">
    <p className="dist-note">
      <strong>{fund.ticker}</strong>: payout {signedPct(payoutMove)} ({money4(payouts[0].amount)} → {money4(payouts.at(-1).amount)}),
      {' '}price {prices.loading ? 'loading…' : prices.error ? 'unavailable' : `${signedPct(priceMove)} (${closes.length ? `${money(closes[0].close)} → ${money(closes.at(-1).close)}` : DASH})`}
      {' '}from {shortDate(from)} to {shortDate(range.end)}.{fund.netAnnualized ? ` It now pays at a different frequency, so per year the payout changed ${signedPct(fund.netPct)}.` : ''}
      {fund.sensitivity && <>{' '}{sensitivityText(fund.sensitivity)}</>}
    </p>
    <ThemedPlot themeSurface
      data={[
        { type: 'scatter', mode: 'lines+markers', name: 'Payout per share', x: payoutX, y: payoutY, line: { shape: 'hv', color: LINE, width: 2 },
          marker: { color: [...colors, 'rgba(0,0,0,0)'], size: 8 }, hovertemplate: '%{x}<br>Payout $%{y:.4f}<extra></extra>' },
        ...(specials.length ? [{ type: 'scatter', mode: 'markers', name: 'Special (not compared)', x: specials.map(sp => sp.date), y: specials.map(sp => sp.amount),
          marker: { color: SPECIAL, size: 9, symbol: 'diamond' }, hovertemplate: '%{x}<br>Special $%{y:.4f}<extra></extra>' }] : []),
        ...(closes.length ? [{ type: 'scatter', mode: 'lines', name: 'Price (close)', yaxis: 'y2', x: closes.map(c => c.date), y: closes.map(c => c.close),
          line: { color: PRICE, width: 1.5 }, hovertemplate: '%{x}<br>Close $%{y:,.2f}<extra></extra>' }] : []),
      ]}
      layout={{ autosize: true, height, margin: { t: 28, r: 70, b: 40, l: 70 }, showlegend: true, legend: { orientation: 'h', y: 1.14 }, hovermode: 'x unified', xaxis: { type: 'date' },
        yaxis: { tickprefix: '$', tickformat: '.4f', title: { text: 'Payout' }, rangemode: 'tozero' },
        yaxis2: { tickprefix: '$', tickformat: ',.2f', title: { text: 'Price', font: { color: PRICE } }, tickfont: { color: PRICE }, overlaying: 'y', side: 'right', showgrid: false } }}
      config={plotConfig} useResizeHandler style={{ width: '100%', minWidth: 0 }} />
  </div>
}

function FundDetail({ fund, events, range, span }) {
  return <tr className="dist-drip-detail"><td colSpan={span}>
    <div className="dist-change-detail">
      <div>
        {fund.changes.length ? <table className="dist-drip-payments">
          <thead><tr><th>Ex-date</th><th>Change</th><th>New payout</th><th>Previous</th></tr></thead>
          <tbody>{fund.changes.map(c => <tr key={c.date}><td>{shortDate(c.date)}</td><td className={tone(c.pct)}>{c.direction === 'raised' ? 'Raised' : 'Cut'} {signedPct(c.pct)}</td><td>{money4(c.amount)}</td><td>{money4(c.previousAmount)}</td></tr>)}</tbody>
        </table> : <p className="dist-note">No raise or cut above the threshold in this period.</p>}
        {fund.specials.length > 0 && <p className="dist-note">Specials in this period (not compared): {fund.specials.map(sp => `${money4(sp.amount)} on ${shortDate(sp.date)}`).join(', ')}.</p>}
        {fund.cadenceChanged && <p className="dist-note">The fund changed how often it pays during this period, so the net change compares annual rates (payout × payments per year) rather than single payments.</p>}
        {fund.stale && <p className="dist-note">No regular payout in over a year: the fund may have stopped paying.</p>}
      </div>
      <PayoutPriceChart fund={fund} events={events} range={range} height={240} />
    </div>
  </td></tr>
}

// Pick any fund in the table and chart its payout against its price.
function FundChartPicker({ funds, range, selected, setSelected, sectionRef }) {
  const listed = funds.filter(f => f.status === 'ok')
  const options = listed.map(f => f.ticker).sort()
  // Until a fund is picked, chart the first one in the table as it is sorted.
  const ticker = options.includes(selected) ? selected : listed[0]?.ticker
  const fund = funds.find(f => f.ticker === ticker)
  if (!fund) return null
  return <section className="dist-chart dist-payout-price" ref={sectionRef}>
    <div className="dist-controls dist-chart-head">
      <h3>Payout vs price</h3>
      <label>Fund <select value={ticker} onChange={e => setSelected(e.target.value)}>{options.map(t => <option key={t} value={t}>{t}</option>)}</select></label>
    </div>
    <PayoutPriceChart key={ticker} fund={fund} events={fund.events} range={range} />
  </section>
}

// What today's shares would earn in a year at the payouts in effect on each date: raises and cuts show as steps.
function IncomeChart({ points, periodLabel }) {
  const first = points[0].income, last = points.at(-1).income
  const change = last - first
  const pct = first > 0 ? change / first * 100 : null
  return <section className="dist-chart">
    <h3>Your annual distribution income over the {periodLabel}</h3>
    <p className="dist-note">Today&apos;s shares × each fund&apos;s payout in effect on that date × payments per year; a fund that first paid during the period counts at that first payout from the start. {money(first)} at the start, {money(last)} now ({formatMoneyDelta(change)}{pct != null ? `, ${signedPct(pct)}` : ''}). Specials are left out; share counts are held at today&apos;s, so buying and selling do not move the line.</p>
    <ThemedPlot themeSurface
      data={[
        { type: 'scatter', mode: 'lines', name: 'Annual income', x: points.map(p => p.date), y: points.map(p => p.income), line: { shape: 'hv', color: LINE, width: 2 }, fill: 'tozeroy', fillcolor: 'rgba(85,185,234,0.10)',
          customdata: points.map(p => [p.income / 12]), hovertemplate: '%{x}<br>Annual income $%{y:,.2f}<br>Per month $%{customdata[0]:,.2f}<extra></extra>' },
      ]}
      layout={{ autosize: true, height: 300, margin: { t: 12, r: 20, b: 45, l: 80 }, showlegend: false, xaxis: { type: 'date' },
        yaxis: { tickprefix: '$', tickformat: ',.0f', range: rangeFor(points.map(p => p.income)) } }}
      config={plotConfig} useResizeHandler style={{ width: '100%' }} />
  </section>
}

// Pad the axis around the data: from zero, a 10% move would barely show.
function rangeFor(values) {
  const lo = Math.min(...values), hi = Math.max(...values)
  const pad = Math.max((hi - lo) * 0.15, hi * 0.02, 1)
  return [Math.max(0, lo - pad), hi + pad]
}

export default function DistributionChanges({ rows, loading, holdings, heldTickers, custom, setCustom, refresh, scope = 'this portfolio' }) {
  const today = localToday()
  const [period, setPeriodState] = useState(() => stored(PERIOD_KEY, '90d', v => PERIODS.some(([id]) => id === v)))
  const [threshold, setThresholdState] = useState(() => Number(stored(THRESHOLD_KEY, '1', v => THRESHOLDS.includes(Number(v)))))
  const [view, setViewState] = useState(() => stored(VIEW_KEY, 'funds', v => v === 'funds' || v === 'events'))
  const [basis, setBasisState] = useState(() => stored(BASIS_KEY, 'latest', v => v === 'latest' || v === 'net'))
  const [customRange, setCustomRange] = useState(() => periodRange('1y', today))
  const [show, setShow] = useState('all')
  const [query, setQuery] = useState('')
  const [input, setInput] = useState('')
  const [expanded, setExpanded] = useState(() => new Set())
  const [chartTicker, setChartTicker] = useState(null)
  const [priceMove, setPriceMoveState] = useState(() => Number(stored(MOVE_KEY, '5', v => Number(v) > 0 && Number(v) <= 50)))
  const setPriceMove = v => { setPriceMoveState(v); if (v > 0 && v <= 50) remember(MOVE_KEY, v) }
  const chartRef = useRef(null)
  const setPeriod = v => { setPeriodState(v); remember(PERIOD_KEY, v) }
  const setThreshold = v => { setThresholdState(v); remember(THRESHOLD_KEY, v) }
  const setView = v => { setViewState(v); remember(VIEW_KEY, v) }
  const setBasis = v => { setBasisState(v); remember(BASIS_KEY, v) }
  const range = periodRange(period, today, customRange)
  const compare = useMemo(() => new Set(custom.filter(t => !heldTickers.has(t))), [custom, heldTickers])

  const shares = useMemo(() => {
    const out = new Map()
    for (const h of holdings) {
      const qty = Number(h.quantity)
      if (qty > 0) out.set(String(h.ticker).toUpperCase(), (out.get(String(h.ticker).toUpperCase()) || 0) + qty)
    }
    return out
  }, [holdings])

  const funds = useMemo(() => rows.map(row => {
    if (row.status !== 'ok') return { ticker: row.ticker, status: row.status || 'loading', message: row.message, changes: [], specials: [], direction: 'unchanged', compare: compare.has(row.ticker) }
    const fund = summarizeFund({ ticker: row.ticker, events: row.events, paymentsPerYear: row.payments_per_year, shares: shares.get(row.ticker), price: row.last_close, priceDate: row.price_date },
      { start: range.start, end: range.end, threshold })
    return { ...fund, frequency: row.frequency, events: row.events, compare: compare.has(row.ticker), shares: shares.get(row.ticker) || 0,
      sensitivity: payoutSensitivity(row.events, { end: range.end }) }
  }), [rows, shares, range.start, range.end, threshold, compare])
  const sensitivity = useMemo(() => portfolioSensitivity(funds), [funds])

  const runRate = useMemo(() => incomeRunRate(rows.filter(r => r.status === 'ok')
    .map(r => ({ ticker: r.ticker, events: r.events, paymentsPerYear: r.payments_per_year, shares: shares.get(r.ticker) })), range), [rows, shares, range.start, range.end]) // eslint-disable-line react-hooks/exhaustive-deps
  const summary = summarizeChanges(funds, basis)
  // As a percent of all your annual distribution income at the start (the income chart's first point), so the card and chart agree.
  const impactPct = summary.incomeImpact != null && runRate[0]?.income > 0 ? summary.incomeImpact / runRate[0].income * 100 : summary.incomeImpactPct
  const needle = query.trim().toUpperCase()
  // A fund that has never paid cash (a growth stock, say) has nothing to compare: it is named below the table, not given a row of dashes.
  const noPayouts = funds.filter(f => f.status === 'no_payouts')
  const matching = funds.filter(f => f.status !== 'no_payouts' && (!needle || f.ticker.includes(needle)))
  const visible = matching.filter(f => show === 'all' || (f.status === 'ok' && fundDirection(f, basis) === show))
  // Every change lists each raise or cut on its own, so Show filters the changes themselves.
  const events = matching.filter(f => f.status === 'ok').flatMap(f => f.changes.map(c => {
    const held = shares.get(f.ticker)
    const perYear = rows.find(r => r.ticker === f.ticker)?.payments_per_year
    return { ...c, ticker: f.ticker, compare: f.compare, impact: held > 0 && perYear > 0 ? c.change * held * perYear : null }
  })).filter(e => show === 'all' || e.direction === show)
  const fundSort = useTableSort(visible, FUND_COLUMNS, { key: 'latestDate', direction: 'desc' })
  const eventSort = useTableSort(events, EVENT_COLUMNS, { key: 'date', direction: 'desc' })
  const unavailable = funds.filter(f => f.status === 'unavailable')
  const toggle = ticker => setExpanded(current => {
    const next = new Set(current)
    if (next.has(ticker)) next.delete(ticker)
    else next.add(ticker)
    return next
  })
  const add = e => {
    e.preventDefault()
    const values = input.toUpperCase().split(/[\s,]+/).filter(t => /^[A-Z0-9.^=\-/]{1,20}$/.test(t))
    if (values.length) { setCustom([...new Set([...custom, ...values])]); setInput('') }
  }
  // By fund: the ticker opens its payout vs price chart under the row. Every
  // change has no expandable rows, so it switches the chart below the table.
  const openChart = (ticker, e) => {
    e.stopPropagation()
    if (view === 'funds') { toggle(ticker); return }
    setChartTicker(ticker)
    requestAnimationFrame(() => chartRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
  }
  const tickerCell = (r, linked = r.status === 'ok') => <>
    {linked ? <button type="button" className="dist-ticker dist-ticker-link" aria-expanded={view === 'funds' ? expanded.has(r.ticker) : undefined}
      title={view === 'funds' ? `${expanded.has(r.ticker) ? 'Hide' : 'Show'} ${r.ticker}'s payout vs price chart` : `Chart ${r.ticker}'s payout vs price below`} onClick={e => openChart(r.ticker, e)}>
      {view === 'funds' && <span className="dist-ticker-caret" aria-hidden="true">{expanded.has(r.ticker) ? '▾' : '▸'}</span>}
      <span className="dist-ticker-name">{r.ticker}</span>
      <svg className="dist-ticker-icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M1.5 13.5h13M2.5 11l3.5-4 3 2.5 4.5-6" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
    </button> : <strong>{r.ticker}</strong>}
    {r.compare && <span className="dist-compare-tag" title={`Added to compare; not held in ${scope}`}>compare</span>}
  </>
  const basisLabel = basis === 'net' ? 'Net change' : 'Latest change'
  const periodLabel = period === 'custom' ? `${shortDate(range.start)} – ${shortDate(range.end)}` : `${PERIODS.find(([id]) => id === period)[1].toLowerCase()} (since ${shortDate(range.start)})`

  const fundCell = (column, r) => {
    if (r.status !== 'ok') {
      if (column.key === 'ticker') return tickerCell(r)
      if (column.key === 'frequency') return <span className="dist-change-status">{r.status === 'no_payouts' ? 'No cash payouts' : r.message || (loading ? 'Loading…' : 'Not available')}</span>
      return DASH
    }
    switch (column.key) {
      case 'ticker': return tickerCell(r)
      case 'frequency': return r.frequency || DASH
      case 'current': return <strong>{money4(r.current)}</strong>
      case 'distRate': return r.distRate == null ? DASH : <span title={`${money4(r.current)} × ${Math.round(r.distRate / r.current)} payments a year`}>{money(r.distRate)}</span>
      case 'distPct': return r.distPct == null ? DASH : <span title={`${money(r.distRate)} ÷ ${money(r.distPrice)} ${r.distPriceIsLatest ? 'latest close' : 'close before the current ex-date'}`}>{r.distPct.toFixed(2)}%</span>
      case 'currentDate': return shortDate(r.currentDate)
      case 'latest': return changeLabel(r.latestChange) || <span className="dist-change-status">No change</span>
      case 'previous': return money4(r.latestChange?.previousAmount)
      case 'latestDate': return r.latestChange ? shortDate(r.latestChange.date) : DASH
      case 'netPct': return r.cadenceChanged && r.netPct == null ? <span className="dist-change-status" title="The fund changed how often it pays in this period, at a frequency that is not known for both payouts">Frequency changed</span>
        : <span className={tone(r.netPct)} title={r.baselineDate ? `${money4(r.baseline)} on ${shortDate(r.baselineDate)} → ${money4(r.current)}${r.netAnnualized ? '. The fund changed how often it pays, so this compares annual rates (payout × payments per year).' : ''}` : undefined}>{signedPct(r.netPct)}{r.netAnnualized && <span className="dist-change-sub"> annual rate</span>}</span>
      case 'moves': return r.raises + r.cuts ? <span><span className="dist-positive">↑{r.raises}</span> <span className="dist-negative">↓{r.cuts}</span></span> : DASH
      case 'yearPct': return r.yearPct == null ? <span className="dist-change-status" title="Under a year of payout history">{DASH}</span>
        : <span className={tone(r.yearPct)} title={`${money4(r.yearAgo)} on ${shortDate(r.yearAgoDate)} → ${money4(r.current)} on ${shortDate(r.currentDate)}${r.yearAnnualized ? '. The fund pays at a different frequency than a year ago, so this compares annual rates per share.' : ' per payment'}`}>{signedPct(r.yearPct)} <span className="dist-change-sub">({formatMoneyDelta(r.yearChange, { digits: r.yearAnnualized ? 2 : 4 })}{r.yearAnnualized ? '/yr' : ''})</span></span>
      case 'incomeImpact': return r.incomeImpact == null ? DASH
        : <span className={tone(r.incomeImpact)}>{impactMoney(r.incomeImpact)} <span className="dist-change-sub">({signedPct(r.incomeBefore > 0 ? r.incomeImpact / r.incomeBefore * 100 : null)})</span></span>
      default: return r[column.key] ?? DASH
    }
  }

  return <>
    <div className="dist-controls">
      <label>Period <select value={period} onChange={e => setPeriod(e.target.value)}>{PERIODS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
      {period === 'custom' && <>
        <label>From <input type="date" value={customRange.start} max={today} onChange={e => setCustomRange(r => ({ ...r, start: e.target.value }))} /></label>
        <label>To <input type="date" value={customRange.end} max={today} onChange={e => setCustomRange(r => ({ ...r, end: e.target.value }))} /></label>
      </>}
      <label>Show <select value={show} onChange={e => setShow(e.target.value)}>
        <option value="all">All funds</option><option value="raised">Raised</option><option value="cut">Cut</option><option value="unchanged">Unchanged</option>
      </select></label>
      {view === 'funds' && <label title="Latest change: the fund's most recent raise or cut in the period. Net over period: its current payout against the payout when the period began.">Based on <select value={basis} onChange={e => setBasis(e.target.value)}>
        <option value="latest">Latest change</option><option value="net">Net over period</option>
      </select></label>}
      <label title="Changes smaller than this are treated as unchanged; funds with variable payouts move a little almost every month.">Ignore changes under <select value={threshold} onChange={e => setThreshold(Number(e.target.value))}>
        {THRESHOLDS.map(t => <option key={t} value={t}>{t === 0 ? 'Show every change' : `${t}%`}</option>)}
      </select></label>
      <label>Filter <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Ticker" /></label>
      <div className="tabs dist-change-view" role="group" aria-label="Table layout">
        <button type="button" className={`tab${view === 'funds' ? ' active' : ''}`} aria-pressed={view === 'funds'} onClick={() => setView('funds')}>By fund</button>
        <button type="button" className={`tab${view === 'events' ? ' active' : ''}`} aria-pressed={view === 'events'} onClick={() => setView('events')}>Every change</button>
      </div>
    </div>
    <div className="dist-controls">
      <form className="dist-add" onSubmit={add}><label>Compare other funds <input value={input} onChange={e => setInput(e.target.value)} placeholder="e.g. SPYI, QQQI" /></label><button type="submit" className="btn btn-primary" disabled={!input.trim()}>Add</button></form>
      <button type="button" className="btn" onClick={refresh} disabled={loading}>Reload market data</button>
    </div>
    {custom.length > 0 && <div className="dist-chips">{custom.map(t => <button key={t} className="dist-chip" type="button" title={`Remove ${t} from comparison`} onClick={() => setCustom(custom.filter(v => v !== t))}>{t} ×</button>)}</div>}
    {loading && <div className="dist-loading" role="status"><span className="spinner" /> Loading distribution history…</div>}

    <div className="summary-strip">
      <Metric label="Raised" value={summary.raised} sub={`${basisLabel} in the ${periodLabel}`} color="dist-positive" />
      <Metric label="Cut" value={summary.cut} sub={`${basisLabel} in the ${periodLabel}`} color={summary.cut ? 'dist-negative' : ''} />
      <Metric label="Unchanged" value={summary.unchanged} sub={`of ${summary.withData} funds with payout history`} />
      <Metric label="Annual income impact" value={<>{impactMoney(summary.incomeImpact)}{impactPct != null && <span className="dist-change-sub"> ({signedPct(impactPct)})</span>}</>} color={tone(summary.incomeImpact)}
        sub={summary.impactCount ? `Net payout changes × your shares across ${summary.impactCount} held ${summary.impactCount === 1 ? 'fund' : 'funds'}; % of your annual distribution income at the start of the period` : 'No held fund changed in this period'} />
      <SensitivityCard sensitivity={sensitivity} move={priceMove} setMove={setPriceMove} />
    </div>

    <h2>{view === 'funds' ? 'Distribution changes by fund' : 'Every raise and cut'}</h2>
    {view === 'funds' ? <div className="holdings-table-wrap dist-table-wrap"><table className="holdings-table dist-table dist-changes-table">
      <thead><tr>{FUND_COLUMNS.map(column => <DistributionSortHeader key={column.key} column={column} sort={fundSort.sort} onSort={fundSort.onSort} />)}</tr></thead>
      <tbody>{fundSort.sorted.map(r => {
        const open = expanded.has(r.ticker)
        const clickable = r.status === 'ok'
        return <Fragment key={r.ticker}>
          <tr className={[clickable && 'dist-drip-row', open && 'dist-selected-row', r.compare && 'dist-compare-row', r.status === 'ok' && fundDirection(r, basis) !== 'unchanged' && `dist-change-${fundDirection(r, basis)}`].filter(Boolean).join(' ')}
            onClick={clickable ? () => toggle(r.ticker) : undefined} title={clickable ? 'Click the ticker or row to see each change and a payout vs price chart' : r.message}>
            {FUND_COLUMNS.map(column => <td key={column.key} className={`${column.text ? 'dist-left' : ''} ${column.key === 'current' ? 'dist-highlight' : ''}`}>{fundCell(column, r)}</td>)}
          </tr>
          {open && <FundDetail fund={r} events={r.events} range={range} span={FUND_COLUMNS.length} />}
        </Fragment>
      })}</tbody>
    </table>{!visible.length && !loading && <div className="dist-empty">{funds.length ? 'No funds match this selection.' : 'No income-paying holdings. Add a fund ticker above to check its distribution changes.'}</div>}</div>
      : <div className="holdings-table-wrap dist-table-wrap"><table className="holdings-table dist-table dist-changes-table">
        <thead><tr>{EVENT_COLUMNS.map(column => <DistributionSortHeader key={column.key} column={column} sort={eventSort.sort} onSort={eventSort.onSort} />)}</tr></thead>
        <tbody>{eventSort.sorted.map(e => <tr key={`${e.ticker}:${e.date}`} className={[e.compare && 'dist-compare-row', `dist-change-${e.direction}`].filter(Boolean).join(' ')}>
          <td className="dist-left">{tickerCell(e, true)}</td>
          <td className={`dist-left ${tone(e.pct)}`}>{e.direction === 'raised' ? 'Raised' : 'Cut'} {signedPct(e.pct)}</td>
          <td className="dist-highlight"><strong>{money4(e.amount)}</strong></td>
          <td>{money4(e.previousAmount)}</td>
          <td>{shortDate(e.date)}</td>
          <td className={tone(e.impact)}>{impactMoney(e.impact)}</td>
        </tr>)}</tbody>
      </table>{!events.length && !loading && <div className="dist-empty">No raises or cuts {threshold ? `of ${threshold}% or more ` : ''}in the {periodLabel}.</div>}</div>}

    {!loading && runRate.length > 1 && runRate.some(p => p.income > 0) && <IncomeChart points={runRate} periodLabel={periodLabel} />}
    {!loading && <FundChartPicker funds={view === 'funds' ? fundSort.sorted : matching} range={range} selected={chartTicker} setSelected={setChartTicker} sectionRef={chartRef} />}
    {!loading && noPayouts.length > 0 && <p className="dist-note">Never paid a cash distribution, so not listed: {noPayouts.map(f => f.ticker).join(', ')}.</p>}
    {!loading && unavailable.length > 0 && <p className="dist-note">Market history unavailable for {unavailable.map(f => f.ticker).join(', ')}; try Reload market data.</p>}
    <p className="dist-note">Each regular payout is compared with the regular payout before it, dated by ex-date (cash usually arrives a few days later). Specials, such as year-end capital-gains distributions or an extra payment, are not compared, so they never show as a raise or the next payout as a cut. Current payout is the latest regular payout on or before the end of the period; distribution rate annualizes it at its payment frequency, and current distribution % divides that by the latest closing price. Net over period compares it with the payout in effect when the period began (or the first payout, for a fund that started paying during it). Changes smaller than the threshold count as unchanged. When a fund changes how often it pays, it is compared at annual rates (payout × payments per year) instead of per payment. 1-yr change compares the current payout with the one in effect a year before it, regardless of the period. Income impact uses today&apos;s shares and payment frequency; its percent is the change in that income. Amounts are per share and adjusted for splits.</p>
  </>
}
