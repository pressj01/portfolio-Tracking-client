import { useCallback, useEffect, useState } from 'react'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { formatMoney } from '../utils/money'
import NotFinancialAdviceNotice from '../components/NotFinancialAdviceNotice'
import LotSortHeader from '../components/LotSortHeader'
import useTableSort from '../utils/useTableSort'

// Stress Test tab of the Diversification page: portfolio value and income if a
// past crash (or a market move you choose) happened again. Backed by
// POST /api/stress-test (backend/stress_scenarios.py). The page supplies the
// title and intro.

const ASSUMPTION_LABELS = {
  market_move: { label: 'S&P 500 move', hint: 'The market fall (or rise) to apply, in %' },
  dividend_change: { label: 'Dividend change', hint: 'Change in dividends from stocks and ordinary funds, in %' },
  cef_distribution_change: { label: 'CEF distribution change', hint: 'Change in closed-end fund distributions, in %' },
  option_premium_change: { label: 'Option premium change', hint: 'Change in the premium option-income funds collect, in %. Premiums rise when implied volatility spikes; their income also moves with the fund price' },
}
const SOURCE_LABEL = {
  own_history: 'Own history',
  beta: 'Beta × S&P',
  assumed_beta: 'Assumed beta 1',
  no_data: 'No price data',
}
const SOURCE_NOTE = {
  own_history: 'Its actual price change over the scenario window',
  beta: 'Did not trade then: its beta to SPY (last 3 years) times the S&P move',
  assumed_beta: 'Under a year of prices to measure a beta, so it is assumed to move like the S&P',
  no_data: 'No price data (a bond held by CUSIP, a sweep fund): left unchanged',
}
const KIND_LABEL = { cef: 'CEF', option_income: 'Option income', etf: 'ETF', other: '' }

// Sortable columns (shared useTableSort + LotSortHeader, as on the page's
// fund table): first click ascending, again to reverse, blanks at the bottom.
// Until a heading is clicked, the biggest dollar loss comes first.
// Source sorts by how solid the estimate is, not alphabetically: a holding's
// own crash history, then a measured beta (ordered by the beta itself, which
// is clipped to -1..3 so it stays inside its band), then an assumed beta of 1,
// then no price data at all.
const SOURCE_ORDER = { own_history: 0, beta: 1, assumed_beta: 2, no_data: 3 }
const sourceSortValue = r => (SOURCE_ORDER[r.source] ?? 4) * 10 + (r.source === 'beta' && r.beta != null ? r.beta + 1 : 0)

const RIGHT = { textAlign: 'right' }
const LEFT = { textAlign: 'left' }
const COLUMNS = [
  { key: 'ticker', label: 'Holding', type: 'string', align: LEFT },
  { key: 'value', label: 'Value', type: 'number', align: RIGHT },
  { key: 'shock_pct', label: 'Change', type: 'number', align: RIGHT, tip: 'Price change in the scenario.' },
  { key: 'value_after', label: 'Value after', type: 'number', align: RIGHT },
  { key: 'dollar_change', label: '$ change', type: 'number', align: RIGHT, value: r => r.value_after - r.value },
  { key: 'source', label: 'Source', type: 'number', align: LEFT, value: sourceSortValue, tip: 'Ascending: own history first, then beta × S&P (lowest beta first), assumed beta 1, and no price data. Hover a cell for details.' },
  { key: 'annual_income', label: 'Income', type: 'number', align: RIGHT },
  { key: 'income_after', label: 'Income after', type: 'number', align: RIGHT },
]

const signedPct = v => (v == null ? '—' : `${v > 0 ? '+' : ''}${Number(v).toFixed(1)}%`)

export default function StressTest() {
  const pf = useProfileFetch()
  const { selection } = useProfile()
  const [scenario, setScenario] = useState('gfc')
  const [scenarios, setScenarios] = useState([])
  const [assumptions, setAssumptions] = useState(null)
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const run = useCallback((id, values) => {
    setLoading(true)
    setError(null)
    pf('/api/stress-test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ scenario: id, assumptions: values || undefined }),
    })
      .then(r => r.json())
      .then(d => {
        if (d.scenarios) setScenarios(d.scenarios)
        if (d.error) { setError(d.error); return }
        setResult(d)
        if (d.assumptions) setAssumptions(d.assumptions)
      })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [pf])

  useEffect(() => { run(scenario) }, [run, selection?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  const pick = id => { setScenario(id); setAssumptions(null); run(id) }
  const { sorted: holdingRows, sort, onSort } = useTableSort(result?.holdings, COLUMNS)
  const t = result?.totals
  // Header cells stick to the top of the table's own scroll area.
  const th = {
    textAlign: 'left', padding: '6px 8px', color: 'var(--text-dim-2)', fontWeight: 600, fontSize: '0.75rem',
    whiteSpace: 'nowrap', position: 'sticky', top: 0, zIndex: 2, background: 'var(--surface-sunken, var(--surface))',
    borderBottom: '1px solid var(--grid-line)',
  }
  const td = { padding: '5px 8px', fontSize: '0.8rem' }
  const num = { ...td, textAlign: 'right', whiteSpace: 'nowrap' }
  const inputStyle = { width: 80, background: 'var(--surface)', color: 'var(--text)', border: '1px solid var(--border)', borderRadius: 4, padding: '3px 6px' }

  return (
    <div className="stress-test">
      <NotFinancialAdviceNotice />
      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', margin: '0.75rem 0' }}>
        {(scenarios.length ? scenarios : [{ id: 'gfc', label: '2007–09 financial crisis' }]).map(s => (
          <button key={s.id} type="button" className={`btn ${scenario === s.id ? 'btn-primary' : 'btn-secondary'}`}
            disabled={loading} onClick={() => pick(s.id)}
            title={s.start ? `S&P 500 peak ${s.start} to trough ${s.end}` : 'Apply a market move you choose'}>
            {s.label}
          </button>
        ))}
      </div>

      {assumptions && (
        <div className="card" style={{ padding: '0.6rem 0.8rem', display: 'flex', gap: '1rem', flexWrap: 'wrap', alignItems: 'flex-end', fontSize: '0.8rem' }}>
          {Object.keys(assumptions).map(k => (
            <label key={k} title={ASSUMPTION_LABELS[k]?.hint} style={{ color: 'var(--text-muted)' }}>
              <div>{ASSUMPTION_LABELS[k]?.label || k} (%)</div>
              <input type="number" step="1" value={assumptions[k]} style={inputStyle}
                onChange={e => setAssumptions({ ...assumptions, [k]: e.target.value })} />
            </label>
          ))}
          <button type="button" className="btn btn-primary" disabled={loading} onClick={() => run(scenario, assumptions)}>
            {loading ? 'Running…' : 'Run'}
          </button>
          <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)', maxWidth: 420 }}>
            The defaults for each scenario are judgement calls, not measurements. Change them to test your own view.
          </span>
        </div>
      )}

      {loading && !result && <p style={{ color: 'var(--accent-2)' }}>Downloading price history for your holdings…</p>}
      {error && <p style={{ color: 'var(--neg-2)' }}>{error}</p>}

      {result && t && (
        <div style={{ opacity: loading ? 0.5 : 1 }}>
          <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', margin: '0.75rem 0' }}>
            <div className="card" style={{ flex: 1, minWidth: 200, padding: '0.6rem 0.8rem' }}>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-dim-2)' }}>S&amp;P 500 move</div>
              <div style={{ fontSize: '1.4rem', fontWeight: 700, color: result.market_move < 0 ? 'var(--neg-2)' : 'var(--p-4caf50)' }}>{signedPct(result.market_move)}</div>
              <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                {result.scenario.start ? `${result.scenario.start} to ${result.scenario.end}` : 'Your choice'}
              </div>
            </div>
            <div className="card" style={{ flex: 1, minWidth: 200, padding: '0.6rem 0.8rem' }}>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-dim-2)' }}>Holdings value</div>
              <div style={{ fontSize: '1.4rem', fontWeight: 700 }}>{formatMoney(t.value_after)}</div>
              <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                from {formatMoney(t.value)} · <span style={{ color: t.value_change_pct < 0 ? 'var(--neg-2)' : 'var(--p-4caf50)' }}>{signedPct(t.value_change_pct)}</span>
              </div>
            </div>
            <div className="card" style={{ flex: 1, minWidth: 200, padding: '0.6rem 0.8rem' }}>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-dim-2)' }}>Yearly income</div>
              <div style={{ fontSize: '1.4rem', fontWeight: 700 }}>{formatMoney(t.income_after)}</div>
              <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                from {formatMoney(t.income)} · <span style={{ color: t.income_change_pct < 0 ? 'var(--neg-2)' : 'var(--p-4caf50)' }}>{signedPct(t.income_change_pct)}</span>
              </div>
            </div>
          </div>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginBottom: '0.4rem' }}>
            {Object.entries(result.sources || {}).filter(([, n]) => n > 0).map(([k, n]) => `${n} ${SOURCE_LABEL[k].toLowerCase()}`).join(' · ')}
            {' '}— hover a source for what it means. Cash balances are not included.
          </div>

          <div className="sticky-table-wrap" style={{ maxHeight: 'calc(100vh - 260px)' }}>
            <table style={{ width: '100%', borderCollapse: 'separate', borderSpacing: 0 }}>
              <thead>
                <tr>
                  {COLUMNS.map(col => <LotSortHeader key={col.key} column={col} sort={sort} onSort={onSort} style={{ ...th, ...col.align }} />)}
                </tr>
              </thead>
              <tbody>
                {holdingRows.map(r => (
                  <tr key={r.ticker} style={{ borderBottom: '1px solid var(--grid-line)' }}>
                    <td style={td}>
                      <strong>{r.ticker}</strong>{' '}
                      <span style={{ fontSize: '0.68rem', color: 'var(--text-muted)' }}>{KIND_LABEL[r.kind]}</span>
                    </td>
                    <td style={num}>{formatMoney(r.value)}</td>
                    <td style={{ ...num, color: r.shock_pct < 0 ? 'var(--neg-2)' : r.shock_pct > 0 ? 'var(--p-4caf50)' : 'var(--text-muted)' }}>{signedPct(r.shock_pct)}</td>
                    <td style={num}>{formatMoney(r.value_after)}</td>
                    <td style={{ ...num, color: r.value_after < r.value ? 'var(--neg-2)' : 'var(--text-muted)' }}>{formatMoney(r.value_after - r.value)}</td>
                    <td style={{ ...td, fontSize: '0.72rem', color: 'var(--text-muted)', whiteSpace: 'nowrap' }} title={SOURCE_NOTE[r.source]}>
                      {SOURCE_LABEL[r.source]}{r.source === 'beta' && r.beta != null ? ` (β ${r.beta.toFixed(2)})` : ''}
                    </td>
                    <td style={num}>{formatMoney(r.annual_income)}</td>
                    <td style={{ ...num, color: r.income_after < r.annual_income ? 'var(--neg-2)' : r.income_after > r.annual_income ? 'var(--p-4caf50)' : 'var(--text-muted)' }}>{formatMoney(r.income_after)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '0.6rem', maxWidth: 980, lineHeight: 1.5 }}>
            Prices are split-adjusted closes without dividends, so the change is the drop in market value, not total return.
            Holdings are moved over one fixed window (the S&amp;P&rsquo;s peak to trough), not each one&rsquo;s own worst stretch.
            Option-income funds&rsquo; income moves with their price and the premium change; CEF distributions and other
            dividends follow the two change assumptions.
          </p>
        </div>
      )}
    </div>
  )
}
