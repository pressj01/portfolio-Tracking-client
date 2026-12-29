import { Fragment, useEffect, useMemo, useState } from 'react'
import { Link, Navigate, useSearchParams } from 'react-router-dom'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { useCurrency } from '../context/CurrencyContext'
import ThemedPlot from '../components/ThemedPlot'
import DistributionIncomeFloor from './DistributionIncomeFloor'
import DistributionDripLedger from './DistributionDripLedger'
import DistributionChanges from './DistributionChanges'
import IncomeChangeAnalyzer from './IncomeChangeAnalyzer'
import IncomeQuality from './IncomeQuality'
import ForecastAccuracy from './ForecastAccuracy'
import DistributionHealth from './DistributionHealth'
import DividendReliability from './DividendReliability'
import IncomeConcentrationPanel from '../components/IncomeConcentrationPanel'
import DistributionSortHeader from '../components/DistributionSortHeader'
import BuilderModelSelect from '../components/BuilderModelSelect'
import useTableSort from '../utils/useTableSort'
import { payoutYieldSeries } from '../utils/distributionYieldChart'
import { excludeFromHistory, excludeHoldings, exclusionCandidates, exclusionStorageKey, readExcluded, saveExcluded, soldTickers as findSoldTickers, toggleExcluded } from '../utils/distributionExclusions'
import { formatMoney, formatMoneyDelta } from '../utils/money'
import { INCOME_HEALTH_TABS, incomeHealthRedirect } from '../utils/incomeHealthTabs'
import './Distributions.css'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
// The Distributions page keeps the payment records. The questions about how
// safe that income is live on the Income health page, which is this same
// component with the other tab set, so both share one data loader.
const RECORD_TABS = [
  ['monthly', 'Monthly Income'], ['analyzer', 'Distribution Analyzer'], ['changes', 'Distribution Changes'],
  ['income-changes', 'Income Change Analyzer'], ['portfolio', 'Portfolio Income'], ['floor', 'Income Floor'], ['drip', 'DRIP Ledger'],
]
const HEALTH_TABS = INCOME_HEALTH_TABS.map(({ id, label, title }) => [id, label, title])
const HUBS = {
  records: { tabs: RECORD_TABS, path: '/distributions' },
  health: { tabs: HEALTH_TABS, path: '/income-health' },
}
// Each of these renders one section of IncomeQuality.
const QUALITY_VIEWS = { quality: 'score', sustainability: 'timeline', 'at-risk': 'risk' }
// Tabs that leave out the tickers switched off in the exclusion picker.
const EXCLUSION_TABS = new Set(['monthly', 'analyzer', 'portfolio', 'floor'])
const DASH = '—'
const SHOW_SOLD_KEY = 'distributions.showSoldHoldings'
// Testing a Builder model lasts for this app session; the chosen model is remembered.
const USE_MODEL_KEY = 'distributions.useBuilderModel'
const MODEL_ID_KEY = 'distributions.builderModelId'
const STALE_BACKEND_MESSAGE = 'The backend that is running started before Portfolio Builder model testing was added, so it cannot model this portfolio yet. Restart the backend (close the app and any “npm run dev:all” windows, then reopen the app) and try again.'
// `compare` matches --dist-compare in Distributions.css; Plotly cannot read CSS variables.
const COLORS = { actual: '#32b979', estimate: '#e4aa45', reference: '#55b9ea', latest: '#e8a543', compare: '#a275ee' }
const money = v => v == null ? DASH : formatMoney(v)
const money4 = v => v == null ? DASH : formatMoney(v, { digits: 4 })
const deltaMoney = v => v == null ? DASH : formatMoneyDelta(v)
const percent = (v, digits = 1) => v == null ? DASH : `${Number(v).toFixed(digits)}%`
const signedPercent = v => v == null ? DASH : `${v > 0 ? '+' : ''}${percent(v)}`
const tone = v => v == null || v === 0 ? '' : v > 0 ? 'dist-positive' : 'dist-negative'
const num = v => v == null ? DASH : Number(v).toLocaleString(undefined, { maximumFractionDigits: 4 })
const sum = values => values.reduce((s, v) => s + (v || 0), 0)
const sumKnown = values => values.some(v => v != null) ? sum(values) : null
const ratio = (numerator, denominator) => numerator != null && denominator > 0 ? numerator / denominator * 100 : null
const payoutCell = v => v == null || v === 0 ? DASH : money(v)
const plotConfig = { displaylogo: false, responsive: true, modeBarButtonsToRemove: ['lasso2d', 'select2d'] }
const MONTHLY_COLUMNS = [
  { key: 'ticker', label: 'Investment', type: 'string', text: true },
  ...MONTHS.map((label, i) => ({ key: `month-${i}`, label, type: 'number', value: row => row.values[i] })),
  { key: 'total', label: 'Total', type: 'number' },
]
const YEARLY_COLUMNS = [
  { key: 'year', label: 'Year', type: 'number', text: true },
  { key: 'actual', label: 'Confirmed income', type: 'number' },
  { key: 'realized_gain', label: 'Realized gain/loss', type: 'number' },
]
const MODEL_YEARLY_COLUMNS = [YEARLY_COLUMNS[0], { ...YEARLY_COLUMNS[1], label: 'Modeled income' }]

async function readJSON(response) {
  const data = await response.json()
  if (!response.ok || data.error) throw new Error(data.error || `Unable to load data (${response.status})`)
  return data
}

function Metric({ label, value, sub, color }) {
  return <div className="summary-card dist-metric">
    <div className="summary-label">{label}</div>
    <div className={`summary-value ${color || ''}`}>{value}</div>
    {sub && <div className="summary-sub">{sub}</div>}
  </div>
}

function Chart({ title, subtitle, data, layout }) {
  return <section className="dist-chart">
    <h3>{title}</h3>
    {subtitle && <p className="dist-note">{subtitle}</p>}
    <ThemedPlot themeSurface data={data} layout={{ autosize: true, height: 280, margin: { t: 12, r: 20, b: 50, l: 75 },
      legend: { orientation: 'h', y: 1.13 }, ...layout }} config={plotConfig} useResizeHandler style={{ width: '100%' }} />
  </section>
}

function Empty({ children }) { return <div className="dist-empty">{children}</div> }

const listNames = names => names.length <= 1 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`
const shortDate = iso => new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })

// Which portfolio the tabs read: the selected portfolio, or a Portfolio Builder model from any account.
function SourcePicker({ portfolioName, models, useModel, setUseModel, activeModel, setModelId }) {
  const empty = models != null && !models.length
  return <div className="dist-controls dist-source" role="group" aria-label="Portfolio to analyze">
    <label className="dist-checkbox" title="Test a model on supported tabs. Forecast Accuracy and Distribution Health always use the selected portfolio.">
      <input type="checkbox" checked={Boolean(activeModel)} disabled={models == null || empty} onChange={e => setUseModel(e.target.checked)} />
      <span>Test a Portfolio Builder model{activeModel ? '' : <> instead of <strong>{portfolioName}</strong></>}</span>
    </label>
    {useModel && models?.length > 0 && <label>Model <BuilderModelSelect aria-label="Portfolio Builder model" models={models} value={activeModel?.id} onChange={setModelId} /></label>}
    {activeModel?.account_name && <span className="dist-source-hint">Saved in {activeModel.account_name}</span>}
    {empty && <span className="dist-source-hint">No Portfolio Builder models yet. <Link to="/portfolio-builder">Build one</Link> to test it here.</span>}
  </div>
}

// What "modeled" means, shown above every tab while a model is being tested.
function ModelBanner({ model }) {
  const fromRecords = model.pay_dates_from_records || []
  const onExDate = model.pay_dates_on_ex_date || []
  const unavailable = model.unavailable || []
  const priced = model.invested != null ? ` (${money(model.invested)} at the ${model.price_date ? shortDate(model.price_date) : 'latest'} closes)` : ''
  let timing = ''
  if (fromRecords.length) {
    timing = ` Payment dates for ${listNames(fromRecords)} follow how many days after the ex-date your own payment records show ${fromRecords.length === 1 ? 'it pays' : 'they pay'}${onExDate.length ? '; the other holdings are dated on their ex-dates' : ''}.`
  } else if (onExDate.length) {
    timing = ' Payments are dated on their ex-dates; the cash usually arrives a few days later.'
  }
  const missing = unavailable.length ? ` No market history could be loaded for ${listNames(unavailable)}, so ${unavailable.length === 1 ? 'it is' : 'they are'} left out.` : ''
  return <div className="dist-model-banner" role="note">
    <strong>Testing the {model.name} model.</strong> Its income is modeled, not received: each fund&apos;s actual past distributions × the shares this model buys today{priced}, held unchanged back through history.{timing}{missing}
    {' '}Edit the model in <Link to="/portfolio-builder">Portfolio Builder</Link>.
  </div>
}

// Switch individual tickers' distributions off for Monthly Income, Distribution
// Analyzer, Portfolio Income and Income Floor. Saved per portfolio or model.
// Holdings no longer owned are left out unless "Include holdings I no longer own" is ticked.
function ExclusionPicker({ candidates, excluded, setExcluded, unadjusted, scope, showSold, setShowSold, soldTickers, soldThisYear, year }) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const shown = candidates.filter(t => t.includes(query.trim().toUpperCase()))
  const toggle = ticker => setExcluded(toggleExcluded(excluded, ticker))
  return <section className="dist-exclusions" aria-label="Excluded tickers">
    <div className="dist-exclusions-bar">
      <button type="button" className="btn" aria-expanded={open} onClick={() => setOpen(v => !v)}>
        {open ? 'Done' : 'Include / exclude holdings'}{excluded.length ? ` (${excluded.length} off)` : ''}
      </button>
      {excluded.length > 0 ? <>
        <span className="dist-source-hint">Left out of these tabs:</span>
        {excluded.map(t => <button key={t} type="button" className="dist-chip dist-chip-off" title={`Include ${t} again`} onClick={() => toggle(t)}>{t} ×</button>)}
        <button type="button" className="btn btn-sm" onClick={() => setExcluded([])}>Include all</button>
      </> : <span className="dist-source-hint">{setShowSold && !showSold ? 'All holdings you own are included.' : 'All holdings are included.'}</span>}
      {setShowSold && <label className="dist-checkbox dist-exclusions-sold"><input type="checkbox" checked={showSold} onChange={e => setShowSold(e.target.checked)} /> Include holdings I no longer own</label>}
    </div>
    {setShowSold && !showSold && soldThisYear.length > 0 && <p className="dist-note">Leaving out {soldThisYear.length} {soldThisYear.length === 1 ? 'holding' : 'holdings'} you no longer own that paid in {year} ({soldThisYear.join(', ')}), along with their past payments and realized gains in the yearly and lifetime totals. Tick “Include holdings I no longer own” to count {soldThisYear.length === 1 ? 'it' : 'them'}.</p>}
    {open && <div className="dist-exclusions-panel">
      <div className="dist-controls">
        <label>Find ticker <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Ticker" /></label>
        <button type="button" className="btn btn-sm" disabled={!shown.length} onClick={() => setExcluded([...new Set([...excluded, ...shown])].sort())}>Exclude {query.trim() ? 'shown' : 'all'}</button>
        <button type="button" className="btn btn-sm" disabled={!excluded.length} onClick={() => setExcluded(excluded.filter(t => !shown.includes(t)))}>Include {query.trim() ? 'shown' : 'all'}</button>
      </div>
      <div className="dist-exclusions-grid">{shown.map(t => <label key={t} className={`dist-exclusion-toggle${excluded.includes(t) ? ' off' : ''}`}>
        <input type="checkbox" checked={!excluded.includes(t)} onChange={() => toggle(t)} aria-label={`Include ${t} distributions`} /> {t}
        {soldTickers.has(t) && <span className="dist-sold-tag" title="No account in this portfolio holds it any more">sold</span>}
      </label>)}</div>
      {!shown.length && <div className="dist-empty">No matching income tickers.</div>}
      <p className="dist-note">Unticked tickers are left out of Monthly Income, Distribution Analyzer, Portfolio Income and Income Floor, including their totals and charts. Funds you add to compare on the Analyzer are always shown. The choice is saved for {scope}.</p>
    </div>}
    {unadjusted && <p className="dist-note">The running backend is older than this page, so lifetime, yearly and past-30-day totals still include {setShowSold && !showSold ? 'excluded tickers and holdings you no longer own' : 'excluded tickers'}. Restart the app to update them.</p>}
  </section>
}

// Holdings that had not started trading when the selected year began.
function LateStarterNote({ model, year }) {
  const late = model?.late_starters || []
  if (!late.length) return null
  return <p className="dist-note">Started trading during or after {year}: {late.map(l => `${l.ticker} (${shortDate(l.first_date)})`).join(', ')}. {late.length === 1 ? 'It pays' : 'They pay'} nothing before then, so {year} is {late.length === 1 ? 'partial or empty for it' : 'partial or empty for them'}.</p>
}

function MonthlyIncome({ history, holdings, year, setYear, includeEstimates, setIncludeEstimates, query, setQuery, model }) {
  const confirmed = model ? 'Modeled' : 'Confirmed'
  const { rows, totals, actual, estimated, prev, completed, elapsed, partial } = useMemo(() => {
    const currentYear = Number(history.as_of.slice(0, 4))
    const isCurrent = history.year === currentYear
    const elapsed = isCurrent ? Number(history.as_of.slice(5, 7)) : 12
    const completed = isCurrent ? elapsed - 1 : 12
    const descriptions = new Map(holdings.map(h => [h.ticker, h.description || '']))
    const sources = new Map(history.rows.map(row => [row.ticker, row]))
    // Keep currently held income payers visible even in a year with no recorded cash.
    for (const h of holdings) if (isIncomeHolding(h) && !sources.has(h.ticker)) {
      sources.set(h.ticker, { ticker: h.ticker, actual: Array(12).fill(0), estimated: Array(12).fill(0) })
    }
    const rows = [...sources.values()].filter(r => `${r.ticker} ${descriptions.get(r.ticker) || ''}`.toUpperCase().includes(query.trim().toUpperCase()))
      .map(r => {
        const values = r.actual.map((v, i) => i >= elapsed ? null : (v || 0) + (includeEstimates ? r.estimated[i] || 0 : 0))
        return { ...r, description: descriptions.get(r.ticker), values, total: sum(values) }
      }).sort((a, b) => a.ticker.localeCompare(b.ticker))
    const monthTotals = key => MONTHS.map((_, i) => i >= elapsed ? null : sum(rows.map(r => r[key][i])))
    return { rows, totals: monthTotals('values'), actual: monthTotals('actual'), estimated: monthTotals('estimated'),
      prev: query.trim() ? null : sumKnown([history.previous_december.actual, includeEstimates ? history.previous_december.estimated : null]),
      elapsed, completed, partial: isCurrent }
  }, [history, holdings, query, includeEstimates])
  const { sorted, sort, onSort } = useTableSort(rows, MONTHLY_COLUMNS, { key: 'total', direction: 'desc' })
  const changes = totals.map((v, i) => {
    const previous = i === 0 ? prev : totals[i - 1]
    return i < completed && previous != null ? v - previous : null
  })
  const growth = changes.map((v, i) => v == null ? null : ratio(v, i === 0 ? prev : totals[i - 1]))
  const best = completed ? Math.max(...totals.slice(0, completed)) : null
  const total = sum(totals)
  const labels = MONTHS.map((m, i) => partial && i === elapsed - 1 ? `${m} (partial)` : m)
  return <>
    <div className="dist-controls">
      <label>Year <select value={year || history.year} onChange={e => setYear(Number(e.target.value))}>
        {history.years.map(y => <option key={y} value={y}>{y}</option>)}
      </select></label>
      <label>Filter holdings <input value={query} placeholder="Ticker or fund name" onChange={e => setQuery(e.target.value)} /></label>
      <label className="dist-checkbox"><input type="checkbox" checked={includeEstimates} onChange={e => setIncludeEstimates(e.target.checked)} /> {model ? 'Include declared, not yet paid' : 'Include payments not yet imported'}</label>
    </div>
    {model && <LateStarterNote model={model} year={history.year} />}
    {sum(estimated) !== 0 && <p className="dist-note">{model
      ? includeEstimates ? <>Cells marked <span className="dist-estimate-mark">est</span> include distributions already past their ex-date that have not been paid yet.</> : `${money(sum(estimated))} in distributions past their ex-date but not yet paid is excluded.`
      : includeEstimates ? <>Cells marked <span className="dist-estimate-mark">est</span> include estimated payments whose pay date has passed but that no import has confirmed yet, usually because the account has not been imported since. They are replaced by the broker&apos;s figures at the next transactions import.</> : `${money(sum(estimated))} in estimated payments not yet imported is excluded. Enable them to count payments made since an account's last import.`}</p>}
    {history.excluded_duplicate_estimates?.count > 0 && <p className="dist-note">Excluded {history.excluded_duplicate_estimates.count} unsupported duplicate {history.excluded_duplicate_estimates.count === 1 ? 'projection' : 'projections'} ({money(history.excluded_duplicate_estimates.amount)}) for {history.excluded_duplicate_estimates.tickers.join(', ')}. These estimates matched confirmed payments in another account but had no holding or transaction evidence in their own account.</p>}
    <div className="summary-strip">
      <Metric label={`${history.year} ${partial ? 'YTD' : 'total'}`} value={money(total)} sub={includeEstimates ? `${money(sum(estimated))} ${model ? 'declared, not yet paid' : 'not yet imported'}` : model ? 'Modeled payments' : 'Confirmed payment records'} color="dist-positive" />
      <Metric label="Average completed month" value={money(completed ? sum(totals.slice(0, completed)) / completed : null)} sub={`${completed} completed months`} />
      <Metric label="Best completed month" value={money(best)} sub={best > 0 ? MONTHS[totals.indexOf(best)] : model ? 'No modeled income' : 'No recorded income'} />
      <Metric label={partial ? 'Current month' : 'December income'} value={money(totals[elapsed - 1])} sub={`${MONTHS[elapsed - 1]}${partial ? ' · partial' : ''}`} />
    </div>
    <Chart title="Monthly distributions" subtitle={`${model ? `Modeled payments on the ${model.name} model's shares` : 'Cash payments'} by payment date, ${history.year}.${partial ? ' The current month is partial.' : ''}`}
      data={[{ type: 'bar', name: confirmed, x: labels, y: actual, marker: { color: COLORS.actual }, hovertemplate: `%{x}<br>${confirmed}: $%{y:,.2f}<extra></extra>` },
        ...(includeEstimates ? [{ type: 'bar', name: model ? 'Declared, unpaid' : 'Not yet imported', x: labels, y: estimated, marker: { color: COLORS.estimate }, hovertemplate: `%{x}<br>${model ? 'Declared, unpaid' : 'Paid, not yet imported (est.)'}: $%{y:,.2f}<extra></extra>` }] : []),
        { type: 'scatter', mode: 'lines+markers', name: 'Monthly total', x: labels, y: totals, line: { color: COLORS.reference, width: 2 }, hovertemplate: '%{x}<br>Total: $%{y:,.2f}<extra></extra>' }]}
      layout={{ barmode: 'stack', xaxis: { type: 'category' }, yaxis: { tickprefix: '$', rangemode: 'tozero' }, hovermode: 'x unified' }} />
    <h2>Income by holding</h2>
    <div className="holdings-table-wrap dist-table-wrap">
      <table className="holdings-table dist-table dist-matrix">
        <thead><tr>{MONTHLY_COLUMNS.map((column, index) => {
          const current = partial && index === elapsed
          return <DistributionSortHeader key={column.key} column={current ? { ...column, display: `${column.label}*` } : column} sort={sort} onSort={onSort} className={current ? 'dist-current' : ''} />
        })}</tr></thead>
        <tbody>{sorted.map(r => <tr key={r.ticker}><td title={r.description || r.ticker}><strong>{r.ticker}</strong></td>{r.values.map((v, i) => <td key={i} className={partial && i === elapsed - 1 ? 'dist-current' : ''} title={r.estimated[i] ? `${money(r.actual[i])} ${confirmed.toLowerCase()} + ${money(r.estimated[i])} ${model ? 'declared, not yet paid' : 'estimated, not yet imported'}${includeEstimates ? '' : ' (excluded)'}` : undefined}>{payoutCell(v)}{includeEstimates && i < elapsed && Boolean(r.estimated[i]) && <span className="dist-estimate-mark">est</span>}</td>)}<td className="dist-positive"><strong>{money(r.total)}</strong>{includeEstimates && r.estimated.some(v => v) && <span className="dist-estimate-mark" title={model ? 'Total includes declared payments not yet paid' : 'Total includes estimated payments not yet imported'}>est</span>}</td></tr>)}</tbody>
        <tfoot>
          <tr><td>Total</td>{totals.map((v, i) => <td key={i} className={partial && i === elapsed - 1 ? 'dist-current' : ''}>{money(v)}</td>)}<td>{money(total)}</td></tr>
          <tr><td>MoM change</td>{changes.map((v, i) => <td key={i} className={tone(v)}>{deltaMoney(v)}</td>)}<td>{DASH}</td></tr>
          <tr><td>MoM %</td>{growth.map((v, i) => <td key={i} className={tone(v)}>{signedPercent(v)}</td>)}<td>{DASH}</td></tr>
        </tfoot>
      </table>
      {!rows.length && <Empty>{model ? 'No modeled payments match this selection.' : 'No holding-level payment records match this selection.'}</Empty>}
    </div>
    <p className="dist-note">{partial ? '* Current month is in progress; month-over-month change compares completed months only. ' : ''}{model
      ? "Dashes indicate no distribution or a future month. January compares with the preceding December. Every month uses the model's current share counts, so a change from month to month comes from the funds' payouts, not from buying or selling."
      : 'Dashes indicate no recorded distribution or a future month. January compares with the preceding December when available. Imported aggregate-only monthly totals cannot be attributed to individual tickers.'}</p>
  </>
}

function SortableTable({ columns, rows, initialSort = 'ticker', onTicker, selected, footer, groupBy, groupTotals, scope = 'this portfolio' }) {
  const sortColumns = useMemo(() => columns.map(col => ({ ...col, type: col.type || (col.text ? 'string' : 'number') })), [columns])
  const { sorted, sort, onSort } = useTableSort(rows, sortColumns, { key: initialSort, direction: 'asc' })
  const groupNames = groupBy ? [...new Set(sorted.map(groupBy))] : []
  if (sort?.key !== 'category') groupNames.sort((a, b) => String(a).localeCompare(String(b)))
  const groups = groupBy ? groupNames.map(name => [name, sorted.filter(r => groupBy(r) === name)]) : [[null, sorted]]
  const totalCells = row => columns.map((col, i) => <td key={col.key}>{i === 0 ? row.ticker : row[col.key] != null ? col.format?.(row[col.key], row) ?? row[col.key] : DASH}</td>)
  const renderRow = r => <tr key={r.ticker} className={[selected === r.ticker && 'dist-selected-row', r.compare && 'dist-compare-row'].filter(Boolean).join(' ')}>{columns.map(col => <td key={col.key} className={`${col.text ? 'dist-left' : ''} ${col.highlight ? 'dist-highlight' : ''} ${col.signed ? tone(r[col.key]) : ''}`}
      title={col.key === 'ticker' ? r.message || r.description : col.key === 'description' ? r.description : undefined}>
      {col.key === 'ticker' && onTicker ? <button className="dist-ticker" type="button" onClick={() => onTicker(r.ticker)}>{r.ticker}</button> : col.format ? col.format(r[col.key], r) : r[col.key] ?? DASH}
      {col.key === 'ticker' && r.compare && <span className="dist-compare-tag" title={`Added to compare; not held in ${scope}`}>compare</span>}
    </td>)}</tr>
  return <div className="holdings-table-wrap dist-table-wrap"><table className="holdings-table dist-table">
    <thead><tr>{columns.map(col => <DistributionSortHeader key={col.key} column={col} sort={sort} onSort={onSort} />)}</tr></thead>
    <tbody>{groups.map(([name, list]) => <Fragment key={name || 'all'}>
      {name != null && <tr className="dist-group-title-row"><td colSpan={columns.length}>{name} · {list.length} {list.length === 1 ? 'holding' : 'holdings'}</td></tr>}
      {list.map(renderRow)}
      {name != null && groupTotals && <tr className="dist-group-total">{totalCells(groupTotals(list))}</tr>}
    </Fragment>)}</tbody>
    {footer && rows.length > 0 && <tfoot><tr>{totalCells(footer)}</tr></tfoot>}
  </table>{!rows.length && <Empty>No matching data.</Empty>}</div>
}

const ANALYZER_COLUMNS = [
  { key: 'ticker', label: 'Fund', text: true }, { key: 'frequency', label: 'Frequency', text: true },
  { key: 'low', label: 'Low', format: percent, highlight: true, tip: 'Minimum historically observed annualized payout yield' },
  { key: 'average', label: 'Average', format: percent }, { key: 'median', label: 'Median', format: percent },
  { key: 'high', label: 'High', format: percent }, { key: 'latest', label: 'Latest', format: percent, highlight: true },
  { key: 'ttm_yield', label: 'Trailing 12M', format: percent, tip: 'Cash/share over the trailing 365 days divided by the latest available close; requires a full year of price history' },
  { key: 'down_average', label: 'Avg when price fell', format: percent, tip: 'Average annualized payout yield when the pre-ex-date close fell relative to the prior payout' },
  { key: 'up_average', label: 'Avg when price rose', format: percent },
  { key: 'down_up', label: 'Down − Up (pp)', format: v => v == null ? DASH : `${v.toFixed(2)} pp`, signed: true },
  { key: 'price_change', label: 'Price change', format: signedPercent, signed: true, tip: 'First to last available pre-ex-date close, excluding distributions' },
  { key: 'payout_trend', label: 'Payout trend', format: signedPercent, signed: true, tip: 'Average cash/share of the latest three payments vs the previous three' },
  { key: 'latest_amount', label: 'Latest $/payout', format: money4 }, { key: 'latest_date', label: 'Latest ex-date', text: true },
  { key: 'priced_count', label: 'Yield samples', format: (v, r) => v == null ? DASH : `${v} / ${r.payout_count}` },
  { key: 'status', label: 'Data status', text: true, format: (v, r) => (v === 'ok' ? `${r.provider || 'Market data'} · ${r.price_date}` : r.message || v || 'Loading…')
    + (r.recorded_count ? ` · ${r.recorded_count} from your imports (${r.recorded_dates.join(', ')})` : ''),
    tip: 'Payouts the market data provider has not published yet are filled in from imported payments: cash received ÷ shares held before the ex-date' },
]

// Wrapper avoids Array/column callbacks passing a row as the optional precision.
for (const col of ANALYZER_COLUMNS) if (col.format === percent) col.format = v => percent(v)

function Analyzer({ rows, loading, holdings, heldTickers, custom, setCustom, allHoldings, setAllHoldings, refresh, scope = 'this portfolio' }) {
  const [input, setInput] = useState('')
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState(null)
  // Funds added only to compare (not held here) are marked in the chart and table.
  const compare = new Set(custom.filter(t => !heldTickers.has(t)))
  // Adding a fund already held changes no table row, so say why nothing new appeared.
  const alreadyHeld = custom.filter(t => heldTickers.has(t))
  const visible = rows.filter(r => r.ticker.includes(query.trim().toUpperCase())).map(r => compare.has(r.ticker) ? { ...r, compare: true } : r)
  const ranged = visible.filter(r => r.low != null && r.high != null).sort((a, b) => b.average - a.average)
  // Added funds are always charted: a portfolio full of higher payers would
  // otherwise push a ~14% comparison fund below the top-30 cut-off.
  const chartRows = ranged.filter((r, i) => i < 30 || custom.includes(r.ticker))
  // Held and compared funds are split into separate traces, which would
  // reorder the category axis; the layout pins it to this yield ranking.
  const chartTickers = chartRows.map(r => r.ticker)
  const ownedRows = chartRows.filter(r => !r.compare), compareRows = chartRows.filter(r => r.compare)
  const rangeTrace = (list, name, color) => ({ type: 'scatter', mode: 'markers', name, x: list.map(r => r.ticker), y: list.map(r => r.average), marker: { color, size: 10 },
    error_y: { type: 'data', symmetric: false, array: list.map(r => r.high - r.average), arrayminus: list.map(r => r.average - r.low), color, thickness: 2 },
    customdata: list.map(r => [r.low, r.high]), hovertemplate: `%{x}${list[0]?.compare ? ' (compared)' : ''}<br>Average: %{y:.2f}%<br>Low–high: %{customdata[0]:.2f}% – %{customdata[1]:.2f}%<extra></extra>` })
  const detail = visible.find(r => r.ticker === selected && r.events?.length) || visible.find(r => r.events?.length)
  // Specials are not annualized (their yield is null), so on the line they
  // would leave a gap at every special. Draw the regular payouts as the line
  // and each special as its own marker, at payout ÷ prior close.
  const yieldSeries = payoutYieldSeries(detail?.events)
  const specialCount = yieldSeries.specials.length + yieldSeries.unpricedSpecials
  const add = e => {
    e.preventDefault()
    const values = input.toUpperCase().split(/[\s,]+/).filter(t => /^[A-Z0-9.^=\-/]{1,20}$/.test(t))
    if (values.length) { setCustom([...new Set([...custom, ...values])]); setSelected(values[0]); setInput('') }
  }
  return <>
    <div className="dist-controls">
      <form className="dist-add" onSubmit={add}><label>Compare other funds <input value={input} onChange={e => setInput(e.target.value)} placeholder="e.g. SPYI, QQQI" /></label><button type="submit" className="btn btn-primary" disabled={!input.trim()}>Add</button></form>
      <label>Filter <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Ticker" /></label>
      <label className="dist-checkbox"><input type="checkbox" checked={allHoldings} onChange={e => setAllHoldings(e.target.checked)} /> Include non-income holdings</label>
      <button type="button" className="btn" onClick={refresh} disabled={loading}>Reload market data</button>
    </div>
    {custom.length > 0 && <div className="dist-chips">{custom.map(t => <button key={t} className="dist-chip" type="button" title={`Remove ${t} from comparison`} onClick={() => setCustom(custom.filter(v => v !== t))}>{t} ×</button>)}</div>}
    {alreadyHeld.length > 0 && <p className="dist-note">{scope === 'this portfolio' ? 'You already hold' : 'The model already holds'} {alreadyHeld.join(', ')}{scope === 'this portfolio' ? ' in this portfolio' : ''}, so {alreadyHeld.length === 1 ? 'it was' : 'they were'} already in the table below. {alreadyHeld.length === 1 ? 'It now stays' : 'They now stay'} on the chart even when ranked below the top 30.</p>}
    {loading && <div className="dist-loading" role="status"><span className="spinner" /> Loading historical prices and cash distributions…</div>}
    {chartRows.length > 0 && <Chart title="Annualized payout yield range" subtitle={`Historical low to high range, with average and latest payout yield${ranged.length > chartRows.length ? ` (top 30 by average yield${custom.length ? ', plus the funds you added to compare' : ''})` : ''}.${compareRows.length ? ' Funds you added to compare are in purple.' : ''}`}
      data={[...(ownedRows.length ? [rangeTrace(ownedRows, 'Historical average', COLORS.reference)] : []),
        { type: 'scatter', mode: 'markers', name: 'Latest', x: chartTickers, y: chartRows.map(r => r.latest), marker: { color: COLORS.latest, size: 10, symbol: 'diamond' }, hovertemplate: '%{x}<br>Latest: %{y:.2f}%<extra></extra>' },
        ...(compareRows.length ? [rangeTrace(compareRows, 'Compared fund average', COLORS.compare)] : [])]}
      layout={{ xaxis: { type: 'category', categoryorder: 'array', categoryarray: chartTickers, tickvals: chartTickers,
        ticktext: chartRows.map(r => r.compare ? `<b><span style="color:${COLORS.compare}">${r.ticker}</span></b>` : r.ticker), tickangle: chartRows.length > 12 ? -45 : 0 },
        yaxis: { ticksuffix: '%', rangemode: 'tozero' }, margin: { t: 20, l: 65, r: 20, b: 70 } }} />}
    <h2>All fund distributions</h2>
    {!loading && visible.some(r => r.status === 'unavailable') && <p className="dist-note">Market history unavailable for {visible.filter(r => r.status === 'unavailable').length} of {visible.length} displayed funds; see the data status column or retry.</p>}
    <SortableTable rows={visible} columns={ANALYZER_COLUMNS} onTicker={setSelected} selected={detail?.ticker} scope={scope} />
    {!loading && !holdings.length && !custom.length && <p className="dist-note">Add a fund ticker above to compare its distribution history.</p>}
    <p className="dist-note">Scroll the table horizontally for all statistics. Annualized payout yield = cash per share ÷ closing price before the ex-date × payments per year. Historical cadence is inferred from payout intervals; trailing 12M uses the latest available close. Specials (a payout over twice the usual, or an extra payment between regular ones) are not annualized and stay out of the yield range, but count in trailing 12M; a payout listed twice by the market data counts once. Down − Up is a percentage-point difference. These are historical distributions, not total returns or guaranteed future yields. Missing or insufficient observations display a dash.</p>
    {detail && <Chart title={`${detail.ticker} payout yield over time`}
      subtitle={`Select a fund in the table to inspect individual payment yields.${specialCount
        ? ` The line is regular payouts, annualized. Orange diamonds are the ${specialCount} special distribution${specialCount === 1 ? '' : 's'}, each shown once as payout ÷ prior close on the right-hand axis, not annualized${yieldSeries.unpricedSpecials ? ` (${yieldSeries.unpricedSpecials} without a prior close ${yieldSeries.unpricedSpecials === 1 ? 'is' : 'are'} not plotted)` : ''}.`
        : ''}`}
      data={[
        { type: 'scatter', mode: 'lines+markers', name: 'Regular payout, annualized', x: yieldSeries.regular.map(e => e.date), y: yieldSeries.regular.map(e => e.annualizedYield),
          customdata: yieldSeries.regular.map(e => [e.amount, e.close]), line: { color: COLORS.reference, width: 2 },
          hovertemplate: '%{x}<br>Annualized yield: %{y:.2f}%<br>Payout $%{customdata[0]:.4f} · prior close $%{customdata[1]:.2f}<extra></extra>' },
        ...(yieldSeries.specials.length ? [{ type: 'scatter', mode: 'markers', name: 'Special, % of price (one-time)', yaxis: 'y2',
          x: yieldSeries.specials.map(e => e.date), y: yieldSeries.specials.map(e => e.pctOfPrice), customdata: yieldSeries.specials.map(e => [e.amount, e.close]),
          marker: { color: COLORS.latest, size: 10, symbol: 'diamond', line: { color: '#000', width: 1 } },
          hovertemplate: '%{x}<br>Special distribution: %{y:.2f}% of price, one time<br>Payout $%{customdata[0]:.4f} · prior close $%{customdata[1]:.2f}<br>Not annualized<extra></extra>' }] : []),
      ]}
      layout={{ xaxis: { type: 'date' }, yaxis: { ticksuffix: '%', title: { text: 'Annualized yield' }, rangemode: 'tozero' },
        ...(yieldSeries.specials.length ? {
          yaxis2: { ticksuffix: '%', title: { text: 'Special, % of price', font: { color: COLORS.latest } }, tickfont: { color: COLORS.latest }, overlaying: 'y', side: 'right', rangemode: 'tozero', showgrid: false },
          margin: { t: 12, r: 75, b: 50, l: 75 },
        } : {}),
        showlegend: yieldSeries.specials.length > 0 }} />}
  </>
}

function isIncomeHolding(h) { return Number(h.quantity) > 0 && (Number(h.div) > 0 || Number(h.estim_payment_per_year) > 0) }

const PORTFOLIO_COLUMNS = [
  { key: 'ticker', label: 'Ticker', text: true }, { key: 'description', label: 'Fund', text: true }, { key: 'category', label: 'Category', text: true },
  { key: 'cost', label: 'Original cost', format: money }, { key: 'weight', label: 'Cost weight', format: v => percent(v, 2) },
  { key: 'shares', label: 'Shares', format: num }, { key: 'avg_price', label: 'Avg price/share', format: money },
  { key: 'value', label: 'Current value', format: money }, { key: 'cost_change', label: 'Value vs cost', format: signedPercent, signed: true },
  { key: 'ttm_per_share', label: '12M $/share', format: money4 }, { key: 'ttm_income', label: '12M annual income', format: money, highlight: true },
  { key: 'ttm_yoc', label: '12M yield on cost', format: v => percent(v, 2) },
  { key: 'latest_amount', label: 'Latest $/payout', format: money4 }, { key: 'run_income', label: 'Run-rate annual income', format: money, highlight: true },
  { key: 'run_yoc', label: 'Annual run-rate yield', format: v => percent(v, 2) }, { key: 'monthly_yoc', label: 'Monthly run-rate yield', format: v => percent(v, 2) },
  { key: 'income_change', label: 'Run rate − 12M', format: deltaMoney, signed: true },
  { key: 'status', label: 'Data status', text: true },
]

function PortfolioIncome({ holdings, history, market, loading, model }) {
  const [groupByCategory, setGroupByCategory] = useState(true)
  // A model has never sold anything, so it has no realized gains to show.
  const yearlyColumns = model ? MODEL_YEARLY_COLUMNS : YEARLY_COLUMNS
  const yearlySort = useTableSort(history?.yearly || [], yearlyColumns, { key: 'year', direction: 'asc' })
  const rows = useMemo(() => {
    const cost = h => h.original_purchase_value ?? h.purchase_value ?? null
    const totalCost = sum(holdings.map(cost))
    return holdings.map(h => {
      const m = market.get(h.ticker) || {}
      const c = cost(h), shares = Number(h.quantity), value = h.current_value ?? null
      const ttm = m.ttm_per_share == null ? null : m.ttm_per_share * shares
      // Marked one-time on the Holdings screen: received (12M) but never a run rate.
      const run = h.one_time_distribution ? 0
        : m.latest_amount != null && m.payments_per_year != null ? m.latest_amount * m.payments_per_year * shares : null
      return { ticker: h.ticker, description: h.description, category: h.subcategory ? `${h.category || 'Other'} / ${h.subcategory}` : h.category || 'Uncategorized',
        cost: c, weight: ratio(c, totalCost), shares, avg_price: c != null && shares > 0 ? c / shares : null, value,
        cost_change: c > 0 && value != null ? (value / c - 1) * 100 : null,
        ttm_per_share: m.ttm_per_share, ttm_income: ttm, ttm_yoc: ratio(ttm, c), latest_amount: m.latest_amount,
        monthly_yoc: run == null ? null : ratio(run / 12, c), run_yoc: ratio(run, c), run_income: run,
        income_change: ttm != null && run != null ? run - ttm : null, status: `${h.one_time_distribution ? 'One-time distribution, not projected · ' : ''}${m.status === 'ok' ? `${m.provider || 'Market data'} · ${m.price_date}` : m.message || (loading ? 'Loading…' : 'Not available')}` }
    })
  }, [holdings, market, loading])
  const totalsFor = list => {
    const cost = sumKnown(list.map(r => r.cost)), value = sumKnown(list.map(r => r.value))
    const trailing = list.filter(r => r.ttm_income != null), latest = list.filter(r => r.run_income != null)
    const paired = list.filter(r => r.income_change != null)
    const ttm = sumKnown(trailing.map(r => r.ttm_income)), run = sumKnown(latest.map(r => r.run_income))
    const ttmBasis = trailing.filter(r => r.cost > 0), runBasis = latest.filter(r => r.cost > 0)
    const ttmYield = ratio(sumKnown(ttmBasis.map(r => r.ttm_income)), sum(ttmBasis.map(r => r.cost)))
    const runYield = ratio(sumKnown(runBasis.map(r => r.run_income)), sum(runBasis.map(r => r.cost)))
    return { ticker: 'Subtotal', cost, value, weight: sumKnown(list.map(r => r.weight)), cost_change: list.every(r => r.cost != null && r.value != null) && cost > 0 && value != null ? (value / cost - 1) * 100 : null,
      ttm_income: ttm, ttm_yoc: ttmYield, run_income: run, run_yoc: runYield,
      monthly_yoc: runYield == null ? null : runYield / 12, income_change: sumKnown(paired.map(r => r.income_change)), ttm_count: trailing.length, run_count: latest.length }
  }
  const total = totalsFor(rows)
  const top = [...rows].filter(r => r.ttm_income != null || r.run_income != null).sort((a, b) => (b.run_income ?? b.ttm_income) - (a.run_income ?? a.ttm_income)).slice(0, 12)
  const lifetimeIncome = sum((history?.yearly || []).map(r => r.actual))
  const lifetimeGain = sumKnown((history?.yearly || []).map(r => r.realized_gain))
  return <>
    {loading && <div className="dist-loading" role="status"><span className="spinner" /> Loading income estimates from distribution history…</div>}
    <div className="summary-strip">
      <Metric label="Original cost basis" value={money(total.cost)} sub={`${rows.length} income holdings`} />
      <Metric label="Current value" value={money(total.value)} sub={`${signedPercent(total.cost_change)} vs cost`} />
      <Metric label="Trailing 12M annual income" value={money(total.ttm_income)} sub={`${money(total.ttm_income == null ? null : total.ttm_income / 12)} / month · ${percent(total.ttm_yoc, 2)} yield on cost · ${total.ttm_count}/${rows.length} holdings`} color="dist-positive" />
      <Metric label="Latest payout run rate" value={money(total.run_income)} sub={`${money(total.run_income == null ? null : total.run_income / 12)} / month · ${percent(total.run_yoc, 2)} yield on cost · ${total.run_count}/${rows.length} holdings`} color="dist-positive" />
      <Metric label={model ? 'Model income past 30 days' : 'Portfolio income past 30 days'} value={money(history?.past_30_days.actual)} sub={model ? "Modeled payments on the model's shares" : 'Confirmed payments across all holdings'} />
    </div>
    {top.length > 0 && <Chart title="Income contribution by holding" subtitle="Trailing 12-month distributions and latest payout annualized, both applied to today's shares. Up to 12 largest available contributors."
      data={[{ type: 'bar', name: 'Trailing 12M', x: top.map(r => r.ticker), y: top.map(r => r.ttm_income), marker: { color: COLORS.reference }, hovertemplate: '%{x}<br>12M: $%{y:,.2f}<extra></extra>' },
        { type: 'bar', name: 'Latest run rate', x: top.map(r => r.ticker), y: top.map(r => r.run_income), marker: { color: COLORS.actual }, hovertemplate: '%{x}<br>Run rate: $%{y:,.2f}<extra></extra>' }]}
      layout={{ barmode: 'group', xaxis: { type: 'category' }, yaxis: { tickprefix: '$', rangemode: 'tozero' } }} />}
    <div className="dist-controls"><h2>Income positions</h2><label className="dist-checkbox"><input type="checkbox" checked={groupByCategory} onChange={e => setGroupByCategory(e.target.checked)} /> Group by portfolio category</label></div>
    {rows.length ? <SortableTable rows={rows} columns={PORTFOLIO_COLUMNS} footer={{ ...total, ticker: 'Total' }} groupBy={groupByCategory ? r => r.category : null} groupTotals={totalsFor} /> : <Empty>{model ? 'No holding in this model pays distributions.' : 'No current income-paying holdings in this portfolio.'}</Empty>}
    <p className="dist-note">Scroll the table horizontally for all statistics. When grouped, sorting stays within each category; uncheck grouping to sort all holdings together. Cost weight is based on the original cost of the displayed income holdings{model ? ' (for a model, the dollars it puts in each holding)' : ''}. Yield on cost divides modeled annual or monthly income by original cost. Both income estimates use current shares; past 12-month cash actually received may differ. Totals include available market data only; yield-on-cost totals use holdings with both a positive cost and the corresponding estimate.</p>
    {model ? <>
      <h2>Modeled income by year</h2>
      <div className="summary-strip">
        <Metric label="Modeled income, all years" value={money(lifetimeIncome)} sub={history?.yearly?.length ? `${history.yearly[0].year} – ${history.yearly.at(-1).year} on today's model shares` : undefined} color="dist-positive" />
      </div>
    </> : <>
      <h2>Recorded portfolio income &amp; realized gains</h2>
      <div className="summary-strip">
        <Metric label="Lifetime recorded income" value={money(lifetimeIncome)} color="dist-positive" />
        <Metric label="Lifetime recorded realized gains/losses" value={deltaMoney(lifetimeGain)} color={tone(lifetimeGain)} />
        <Metric label="Recorded income + realized gains" value={lifetimeGain == null ? DASH : money(lifetimeIncome + lifetimeGain)} color={tone(lifetimeIncome + (lifetimeGain || 0))} />
      </div>
    </>}
    {(history?.yearly || []).length > 0 && <div className="dist-yearly">
      <div className="holdings-table-wrap dist-table-wrap"><table className="holdings-table dist-table"><thead><tr>{yearlyColumns.map(column => <DistributionSortHeader key={column.key} column={column} sort={yearlySort.sort} onSort={yearlySort.onSort} />)}</tr></thead><tbody>
        {yearlySort.sorted.map(r => <tr key={r.year}><td>{r.year}{Number(history.as_of.slice(0, 4)) === r.year ? ' YTD' : ''}</td><td>{money(r.actual)}</td>{!model && <td className={tone(r.realized_gain)}>{deltaMoney(r.realized_gain)}</td>}</tr>)}
      </tbody></table></div>
      <Chart title={model ? 'Modeled income over time' : 'Recorded income over time'} data={[{ type: 'bar', x: history.yearly.map(r => `${r.year}${Number(history.as_of.slice(0, 4)) === r.year ? ' YTD' : ''}`), y: history.yearly.map(r => r.actual), marker: { color: COLORS.actual }, hovertemplate: '%{x}<br>Income: $%{y:,.2f}<extra></extra>' }]}
        layout={{ height: 240, xaxis: { type: 'category' }, yaxis: { tickprefix: '$', rangemode: 'tozero' }, showlegend: false }} />
    </div>}
    <p className="dist-note">{model
      ? <>Each year is the model&apos;s current share counts times what each fund paid that year; a fund pays nothing in the years before it started trading. These are distributions only, not total return. See <Link to="/portfolio-builder">Portfolio Builder</Link> for the model&apos;s returns and grade.</>
      : <>Lifetime figures cover available payment and realized sale records for the entire selected portfolio, including sold holdings; they are not total return on current positions. See <Link to="/performance">Performance</Link> for transaction-aware portfolio returns.</>}</p>
  </>
}

export default function Distributions({ hub = 'records', pane }) {
  const pf = useProfileFetch()
  useCurrency() // Reformat the tables and cards when display currency changes.
  const { currentProfileName, profileQueryString } = useProfile()
  const { tabs: TABS, path: hubPath } = HUBS[hub] || HUBS.records
  const [routeParams, setSearchParams] = useSearchParams()
  const searchParams = pane ? new URLSearchParams(pane.search) : routeParams
  const requested = searchParams.get('tab')
  const tab = TABS.some(([id]) => id === requested) ? requested : TABS[0][0]
  const redirect = hub === 'records' && !pane ? incomeHealthRedirect(requested, searchParams.get('ticker')) : null
  const setTab = id => {
    if (pane) {
      pane.navigate(hubPath + '?tab=' + id)
      return
    }
    const next = new URLSearchParams(searchParams)
    next.set('tab', id)
    next.delete('ticker')
    setSearchParams(next, { replace: true })
  }
  const [year, setYear] = useState(null)
  const [incomeRange, setIncomeRange] = useState({ period: '90d' })
  const [includeEstimates, setIncludeEstimates] = useState(true)
  const [floorIncludeEstimates, setFloorIncludeEstimates] = useState(false)
  const [monthlyQuery, setMonthlyQuery] = useState('')
  const [showSold, setShowSoldState] = useState(() => {
    try { return localStorage.getItem(SHOW_SOLD_KEY) === '1' } catch { return false }
  })
  const setShowSold = value => {
    setShowSoldState(value)
    try { localStorage.setItem(SHOW_SOLD_KEY, value ? '1' : '0') } catch { /* private mode */ }
  }
  const [snapshot, setSnapshot] = useState(null)
  const [historyState, setHistoryState] = useState(null)
  const [custom, setCustom] = useState([])
  const [allHoldings, setAllHoldings] = useState(false)
  const [refresh, setRefresh] = useState(0)
  const [marketRefresh, setMarketRefresh] = useState(0)
  const [marketState, setMarketState] = useState(null)
  // Source: the selected portfolio (default) or a Portfolio Builder model saved in any account.
  const [useModel, setUseModelState] = useState(() => {
    try { return sessionStorage.getItem(USE_MODEL_KEY) === '1' } catch { return false }
  })
  const [modelId, setModelIdState] = useState(() => {
    try { return Number(localStorage.getItem(MODEL_ID_KEY)) || null } catch { return null }
  })
  const setUseModel = value => {
    setUseModelState(value)
    try { sessionStorage.setItem(USE_MODEL_KEY, value ? '1' : '0') } catch { /* private mode */ }
  }
  const setModelId = value => {
    setModelIdState(value)
    try { localStorage.setItem(MODEL_ID_KEY, String(value)) } catch { /* private mode */ }
  }
  const [modelsState, setModelsState] = useState(null)
  const [exclusionState, setExclusionState] = useState(null)

  useEffect(() => {
    let stale = false
    pf('/api/builder/portfolios').then(readJSON).then(data => { if (!stale) setModelsState({ key: profileQueryString, list: data.portfolios || [] }) })
      .catch(() => { if (!stale) setModelsState({ key: profileQueryString, list: [] }) })
    return () => { stale = true }
  }, [pf, profileQueryString, refresh])

  const models = modelsState?.key === profileQueryString ? modelsState.list : null
  const forecasting = tab === 'forecast-accuracy'
  const concentration = tab === 'concentration'
  // Tabs that load their own data and skip this page's loader.
  const standalone = forecasting || concentration
  const qualityView = QUALITY_VIEWS[tab]
  const quality = Boolean(qualityView)
  const activeModel = !quality && !standalone && useModel && models?.length ? models.find(m => m.id === modelId) || models[0] : null
  const builderId = activeModel?.id ?? null
  // Wait for the model list before loading, so a remembered model does not first load the portfolio.
  const sourceReady = !redirect && !standalone && (quality || !useModel || models != null)
  const snapshotKey = `${profileQueryString}:${refresh}:${builderId ? `model:${builderId}` : 'own'}`
  const historyKey = `${snapshotKey}:${year || 'current'}`
  const exclusionKey = exclusionStorageKey(profileQueryString, builderId)
  // Re-read the saved list whenever the portfolio or model changes.
  const excluded = exclusionState?.key === exclusionKey ? exclusionState.list : readExcluded(exclusionKey)
  const setExcluded = list => {
    saveExcluded(exclusionKey, list)
    setExclusionState({ key: exclusionKey, list })
  }

  useEffect(() => {
    if (!sourceReady) return undefined
    let stale = false
    const path = builderId ? `/api/portfolio-distributions/model-holdings?builder_id=${builderId}` : '/api/holdings'
    pf(path).then(readJSON).then(body => {
      if (!stale) setSnapshot(builderId ? { key: snapshotKey, rows: body.rows, model: body.model } : { key: snapshotKey, rows: body })
    }).catch(e => { if (!stale) setSnapshot({ key: snapshotKey, error: builderId && e.message === 'Not found' ? STALE_BACKEND_MESSAGE : e.message }) })
    return () => { stale = true }
  }, [pf, snapshotKey, builderId, sourceReady])

  useEffect(() => {
    if (!sourceReady) return undefined
    let stale = false
    const params = new URLSearchParams()
    if (year) params.set('year', year)
    if (builderId) params.set('builder_id', builderId)
    const query = params.toString()
    const path = `/api/portfolio-distributions${query ? `?${query}` : ''}`
    pf(path).then(readJSON).then(data => {
      // A backend from before the model tester ignores builder_id and returns the portfolio's own records.
      if (!stale) setHistoryState(builderId && !data.model ? { key: historyKey, error: STALE_BACKEND_MESSAGE } : { key: historyKey, data })
    }).catch(e => { if (!stale) setHistoryState({ key: historyKey, error: e.message }) })
    return () => { stale = true }
  }, [pf, historyKey, year, builderId, sourceReady])

  const currentSnapshot = snapshot?.key === snapshotKey ? snapshot : null
  const currentHistory = historyState?.key === historyKey ? historyState : null
  const holdings = useMemo(() => currentSnapshot?.rows || [], [currentSnapshot])
  const incomeHoldings = useMemo(() => holdings.filter(isIncomeHolding), [holdings])
  const heldTickers = useMemo(() => new Set(holdings.filter(h => Number(h.quantity) > 0).map(h => String(h.ticker).toUpperCase())), [holdings])
  // Whether each held ticker reinvests today (the Holdings DRIP boxes); on Owner, in how many of its accounts.
  // A model has no DRIP setting: the ledger shows it as if every payment were reinvested.
  const dripStatus = useMemo(() => {
    const out = new Map()
    for (const h of holdings) {
      if (!(Number(h.quantity) > 0)) continue
      if (h.model) {
        out.set(String(h.ticker).toUpperCase(), { model: true, on: 0, total: 0, shares_held: Number(h.quantity), percent_of_account: h.percent_of_account })
        continue
      }
      const accounts = Array.isArray(h.reinvest_accounts) ? h.reinvest_accounts : null
      const status = accounts
        ? { on: accounts.filter(a => a.reinvest).length, total: accounts.length }
        : { on: h.reinvest === 'Y' ? 1 : 0, total: 1 }
      out.set(String(h.ticker).toUpperCase(), {
        ...status,
        shares_held: Number(h.quantity),
        percent_of_account: h.percent_of_account,
      })
    }
    return out
  }, [holdings])
  const symbols = [...new Set([...(allHoldings ? holdings : incomeHoldings).map(h => h.ticker), ...custom])].sort()
  const reliability = tab === 'reliability'
  const symbolKey = (reliability || quality ? [...heldTickers].sort() : symbols).join(',')
  const marketKey = `${snapshotKey}:${marketRefresh}:${symbolKey}`
  const marketEnabled = (quality || reliability || tab === 'analyzer' || tab === 'changes' || tab === 'portfolio') && Boolean(currentSnapshot)
  const marketReady = Boolean(marketState?.key === marketKey && marketState.complete)

  useEffect(() => {
    if (!marketEnabled || !symbolKey || marketReady) return
    let stale = false
    const list = symbolKey.split(',')
    const batches = Array.from({ length: Math.ceil(list.length / 30) }, (_, i) => list.slice(i * 30, (i + 1) * 30))
    const loadBatch = async batch => {
      try {
        const data = await readJSON(await pf(`/api/portfolio-distributions/analyzer?tickers=${encodeURIComponent(batch.join(','))}`))
        const byTicker = new Map(data.rows.map(row => [row.ticker, row]))
        return batch.map(ticker => byTicker.get(ticker.toUpperCase()) || { ticker, status: 'unavailable', message: 'No market history returned.' })
      } catch (e) { return batch.map(ticker => ({ ticker, status: 'unavailable', message: e.message })) }
    }
    const load = async () => {
      const rows = []
      for (const batch of batches) {
        if (stale) return
        rows.push(...await loadBatch(batch))
        if (!stale && reliability) setMarketState({ key: marketKey, rows: [...rows], complete: false })
      }
      if (!stale) setMarketState({ key: marketKey, rows, complete: true })
    }
    load()
    return () => { stale = true }
  }, [pf, marketKey, symbolKey, marketEnabled, marketReady, reliability])

  const marketRows = marketReady ? marketState.rows : []
  const market = new Map(marketRows.map(row => [row.ticker, row]))
  const loadingMarket = marketEnabled && Boolean(symbolKey) && !marketReady
  const marketRowsFor = list => list.map(ticker => market.get(ticker) || { ticker, status: marketReady ? 'unavailable' : 'loading', message: marketReady ? 'No market history returned for this symbol.' : 'Loading…' })
  const loading = !sourceReady || !currentSnapshot || !currentHistory
  const error = currentSnapshot?.error || currentHistory?.error
  const data = currentHistory?.data
  // The model's name and pricing (holdings call) and its coverage notes (history call).
  const model = activeModel && !loading && !error ? { ...currentSnapshot?.model, ...data?.model, id: activeModel.id, name: activeModel.name } : null
  const sourceName = activeModel ? activeModel.name : currentProfileName
  const viewKey = `${profileQueryString}:${builderId ? `model:${builderId}` : 'own'}`
  const exclusionsApply = EXCLUSION_TABS.has(tab)
  const excludedSet = new Set(excluded)
  // Tickers with payment records that no account here holds any more; a model has none.
  const soldTickers = model ? new Set() : findSoldTickers(data, heldTickers)
  const hideSold = !model && !showSold
  const soldThisYear = (data?.rows || []).map(r => String(r.ticker).toUpperCase()).filter(t => soldTickers.has(t))
  const effectiveExcluded = hideSold ? [...new Set([...excluded, ...soldTickers])] : excluded
  const shownData = exclusionsApply ? excludeFromHistory(data, effectiveExcluded) : data
  const shownHoldings = exclusionsApply ? excludeHoldings(holdings, excluded) : holdings
  const shownIncomeHoldings = exclusionsApply ? excludeHoldings(incomeHoldings, excluded) : incomeHoldings
  // Funds added to compare stay on the Analyzer even if excluded as holdings.
  const analyzerSymbols = symbols.filter(t => !excludedSet.has(String(t).toUpperCase()) || custom.includes(t))

  if (redirect) return <Navigate to={redirect} replace />
  const question = TABS.find(([id]) => id === tab)?.[2]

  return <div className="page dashboard distributions-page">
    {hub === 'health'
      ? <header className="dist-page-header"><div><h1>Income health</h1><p className="dist-note">Is the income safe, where does it come from, and how well have the estimates held up? <strong>{sourceName}</strong>{activeModel ? ` (Portfolio Builder model saved in ${activeModel.account_name || currentProfileName})` : ''}{data && !standalone ? ` · through ${data.as_of}` : ''}. Payment records are on <Link to="/distributions">Distributions</Link>.</p></div>
        {!concentration && <button type="button" className="btn" onClick={() => setRefresh(v => v + 1)} disabled={!standalone && loading}>Refresh data</button>}</header>
      : <header className="dist-page-header"><div><h1>Distributions</h1><p className="dist-note">Track payment history, compare payout yields and understand where portfolio income comes from. <strong>{sourceName}</strong>{activeModel ? ` (Portfolio Builder model saved in ${activeModel.account_name || currentProfileName})` : ''}{data ? ` · through ${data.as_of}` : ''}. Whether that income is safe is on <Link to="/income-health">Income health</Link>.</p></div>
        <button type="button" className="btn" onClick={() => setRefresh(v => v + 1)} disabled={loading}>Refresh data</button></header>}
    {!quality && !standalone && <SourcePicker portfolioName={currentProfileName} models={models} useModel={useModel} setUseModel={setUseModel} activeModel={activeModel} setModelId={setModelId} />}
    {model && <ModelBanner model={model} />}
    <div className="tabs dist-tabs" aria-label={hub === 'health' ? 'Income health views' : 'Distribution views'}>{TABS.map(([id, label, title]) => <button key={id} type="button" title={title} aria-pressed={tab === id} className={`tab${tab === id ? ' active' : ''}`} onClick={() => setTab(id)}>{label}</button>)}</div>
    {question && <p className="dist-note">{question}</p>}
    {forecasting && <ForecastAccuracy key={profileQueryString} refreshKey={refresh} />}
    {concentration && <IncomeConcentrationPanel key={profileQueryString} />}
    {!standalone && error && <div className="alert alert-error" role="alert">{error}</div>}
    {!standalone && loading && <div className="dist-loading" role="status"><span className="spinner" /> {activeModel ? `Modeling ${activeModel.name}'s distributions from each fund's history…` : 'Loading portfolio distributions…'}</div>}
    {!standalone && !loading && !error && data && <>
      {exclusionsApply && <ExclusionPicker candidates={exclusionCandidates(data, holdings, excluded, { allHoldings }).filter(t => !hideSold || !soldTickers.has(t) || excluded.includes(t))} excluded={excluded} setExcluded={setExcluded} unadjusted={Boolean(shownData?.aggregatesUnadjusted)} scope={model ? 'this model' : 'this portfolio'}
        showSold={showSold} setShowSold={model ? null : setShowSold} soldTickers={soldTickers} soldThisYear={soldThisYear} year={data.year} />}
      {tab === 'monthly' && <MonthlyIncome history={shownData} holdings={shownHoldings} year={year} setYear={setYear} includeEstimates={includeEstimates} setIncludeEstimates={setIncludeEstimates} query={monthlyQuery} setQuery={setMonthlyQuery} model={model} />}
      {tab === 'changes' && <DistributionChanges rows={marketRowsFor(symbols)} loading={loadingMarket} holdings={holdings} heldTickers={heldTickers} custom={custom} setCustom={setCustom} refresh={() => setMarketRefresh(v => v + 1)} scope={model ? 'this model' : 'this portfolio'} />}
      {tab === 'income-changes' && <IncomeChangeAnalyzer key={snapshotKey} today={data.as_of} model={model} range={incomeRange} setRange={setIncomeRange} />}
      {tab === 'analyzer' && <Analyzer rows={marketRowsFor(analyzerSymbols)} loading={loadingMarket} holdings={shownIncomeHoldings} heldTickers={heldTickers} custom={custom} setCustom={setCustom} allHoldings={allHoldings} setAllHoldings={setAllHoldings} refresh={() => setMarketRefresh(v => v + 1)} scope={model ? 'this model' : 'this portfolio'} />}
      {quality && <IncomeQuality key={snapshotKey} view={qualityView} holdings={holdings} asOf={data.as_of} planning={!model}
        marketRows={marketRows} loading={loadingMarket} focus={searchParams.get('ticker')} />}
      {tab === 'health' && <DistributionHealth refreshKey={refresh} model={model} />}
      {reliability && <DividendReliability key={snapshotKey} model={model} asOf={data.as_of}
        total={heldTickers.size} loading={loadingMarket} rows={marketState?.key === marketKey ? marketState.rows : []} />}
      {tab === 'portfolio' && <PortfolioIncome holdings={shownIncomeHoldings} history={shownData} market={market} loading={loadingMarket} model={model} />}
      {tab === 'drip' && <DistributionDripLedger key={viewKey} refreshKey={refresh} showSold={model ? true : showSold} setShowSold={model ? null : setShowSold} heldTickers={heldTickers} dripStatus={dripStatus} model={model} />}
      {tab === 'floor' && <DistributionIncomeFloor key={viewKey} history={shownData} holdings={shownHoldings} year={year} setYear={setYear} includeEstimates={floorIncludeEstimates} setIncludeEstimates={setFloorIncludeEstimates} model={model} />}
    </>}
  </div>
}
