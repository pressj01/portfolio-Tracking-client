// Diversification → Income: where the portfolio's income actually comes from.
// Value-weighted diversification can look broad while most of the income
// rests on a few funds, one issuer or one strategy; this view weights by
// expected annual income instead.
import { Fragment, useEffect, useMemo, useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'
import { useNavAssessment } from '../utils/navAssessment'
import { formatMoney } from '../utils/money'
import { DIMENSIONS, NEEDS_NAV, groupIncome, headline } from '../utils/incomeConcentration'
import './IncomeConcentrationPanel.css'

const pct = (share, digits = 1) => `${(share * 100).toFixed(digits)}%`
const money = value => formatMoney(value, { digits: 0 })

const DIMENSION_NOTE = {
  holding: 'Each holding’s expected annual income, summed across the accounts in this portfolio.',
  issuer: 'The fund company behind each fund. A stock, REIT or BDC is its own issuer.',
  underlying: 'The index or asset each fund tracks, from the NAV assessment. Two funds on the same index are one exposure.',
  strategy: 'The fund type the NAV assessment assigns, such as broad equity with an income overlay.',
  sector: 'Each fund’s income split by its sector weights, the same look-through Sector Exposure uses for value.',
  options: 'Whether the fund sells calls, puts or both, from its holdings, your NAV-check answer or the app’s covered-call check.',
  frequency: 'How often each holding pays, from its payment frequency setting.',
}

function Help() {
  return (
    <details className="tracker-help ic-help">
      <summary>How to read Income Concentration</summary>
      <p className="tracker-help-footer">
        Most diversification measures weight holdings by market value. This one weights them by the income they are
        expected to pay, because an income portfolio can hold dozens of funds and still depend on a handful of them.
      </p>
      <div className="tracker-help-grid">
        <section className="tracker-help-wide">
          <h3>How to use it</h3>
          <ol>
            <li>Pick the portfolio at the top of the app.</li>
            <li>Read the summary cards: how many holdings pay half of your income, what the top 10 pay, and the largest shared strategy.</li>
            <li>Choose a way to group income: Holding, Issuer, Underlying index, Strategy, Sector, Covered-call exposure or Payment frequency.</li>
            <li>Check the largest group, the top 3 and the effective number of sources, then click a row to see which holdings make it up.</li>
          </ol>
        </section>
        <section>
          <h3>The numbers</h3>
          <ul>
            <li><strong>Annual income</strong> is each holding&apos;s expected annual distributions, the same estimate the What-If Sandbox and Income Quality use.</li>
            <li><strong>Share</strong> is that group&apos;s part of the portfolio&apos;s income. Holdings that pay nothing are left out.</li>
            <li><strong>Top 3</strong> is the income from the three largest groups together.</li>
            <li><strong>Effective sources</strong> is 1 ÷ the sum of each share squared. Ten equal sources give 10; one source paying everything gives 1. A portfolio of 45 funds whose income behaves like 6 sources is more concentrated than the count suggests.</li>
          </ul>
        </section>
        <section>
          <h3>Where the groupings come from</h3>
          <ul>
            <li><strong>Issuer</strong>: the issuer recorded for the fund, else the app&apos;s issuer names, Yahoo&apos;s fund family or the provider lists. As a last resort it is read from the fund&apos;s own name, marked &quot;from the fund name&quot;.</li>
            <li><strong>Underlying index</strong>, <strong>Strategy</strong> and <strong>Covered-call exposure</strong> come from the NAV assessment and fill in once it loads.</li>
            <li><strong>Sector</strong> splits a fund&apos;s income by its sector weights. Run a refresh on the Sectors tab if most income shows as Unclassified.</li>
          </ul>
        </section>
        <section className="tracker-help-wide">
          <h3>What it does not tell you</h3>
          <ul>
            <li>Concentration is not a verdict: a large share from a sound fund can be fine. Pair it with Income Quality and Income at Risk to see whether the concentrated income is sustainable.</li>
            <li>Income estimates follow each holding&apos;s current payment rate and can change when a fund changes its distribution.</li>
          </ul>
        </section>
      </div>
    </details>
  )
}

export default function IncomeConcentrationPanel() {
  const pf = useProfileFetch()
  const nav = useNavAssessment('1Y')
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [dimension, setDimension] = useState('holding')
  const [open, setOpen] = useState(null)

  useEffect(() => {
    let active = true
    pf('/api/income-concentration')
      .then(async r => {
        const body = await r.json()
        if (!r.ok || body.error) throw new Error(body.error || 'Could not load income concentration.')
        return body
      })
      .then(body => { if (active) { setData(body); setError(null) } })
      .catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [pf])

  const metaByTicker = useMemo(() => {
    const results = nav.data?.results
    return Array.isArray(results) ? Object.fromEntries(results.map(r => [String(r.ticker).toUpperCase(), r])) : null
  }, [nav.data])

  const positions = data?.positions
  const top = useMemo(() => positions && headline(positions, metaByTicker), [positions, metaByTicker])
  const grouped = useMemo(() => positions && groupIncome(positions, metaByTicker || {}, dimension), [positions, metaByTicker, dimension])
  const waitingForNav = NEEDS_NAV.has(dimension) && !metaByTicker

  if (error) return <div className="card"><p role="alert">{error}</p></div>
  if (!data) return <div className="card"><p role="status"><span className="spinner" /> Loading income by holding…</p></div>
  if (!top.total) return <div className="card"><p>No holding in this portfolio has expected income yet.</p></div>

  const unclassified = dimension === 'sector' && grouped.groups.find(g => g.key === 'Unclassified')

  return (
    <div className="ic">
      <Help />

      <div className="ic-cards">
        <div className="card">
          <span>Annual income</span>
          <strong>{money(top.total)}</strong>
          <small>{top.paying} of {top.held} holdings pay income</small>
        </div>
        <div className="card">
          <span>Half your income comes from</span>
          <strong>{top.half} holding{top.half === 1 ? '' : 's'}</strong>
          <small>{top.eighty} holding{top.eighty === 1 ? '' : 's'} pay 80%</small>
        </div>
        <div className="card">
          <span>Top {top.topN} holdings</span>
          <strong>{pct(top.topShare)}</strong>
          <small>of annual income</small>
        </div>
        <div className="card">
          <span>Largest shared strategy</span>
          {top.strategy ? <>
            <strong>{pct(top.strategy.share)}</strong>
            <small>from {top.strategy.funds} holding{top.strategy.funds === 1 ? '' : 's'}: {top.strategy.label}</small>
          </> : <><strong>…</strong><small>{nav.error ? 'NAV assessment unavailable' : 'Loading the NAV assessment…'}</small></>}
        </div>
      </div>

      <div className="card">
        <div className="ic-dimensions" role="group" aria-label="Group income by">
          {DIMENSIONS.map(([key, label]) => (
            <button key={key} type="button" className={`btn btn-sm ${dimension === key ? 'btn-active' : ''}`}
              aria-pressed={dimension === key} onClick={() => { setDimension(key); setOpen(null) }}>
              {label}
            </button>
          ))}
        </div>
        <p className="ic-note">{DIMENSION_NOTE[dimension]}</p>

        {waitingForNav ? (
          <p role="status">{nav.error ? `The NAV assessment could not load: ${nav.error}` : <><span className="spinner" /> Loading the NAV assessment for this grouping…</>}</p>
        ) : <>
          <div className="ic-stats">
            <div><span>Groups</span><strong>{grouped.count}</strong></div>
            <div><span>Largest</span><strong>{pct(grouped.largest?.share || 0)}</strong><small>{grouped.largest?.key}</small></div>
            <div><span>Top 3</span><strong>{pct(grouped.top3)}</strong></div>
            <div><span>Effective sources</span><strong>{grouped.effective.toFixed(1)}</strong><small>of {grouped.count}</small></div>
          </div>
          {unclassified && unclassified.share > 0.25 && (
            <p className="ic-warn">{pct(unclassified.share, 0)} of income has no sector data yet. Run a refresh on the Sectors tab to classify it.</p>
          )}
          <div className="holdings-table-wrap">
            <table className="holdings-table ic-table" aria-label={`Income by ${dimension}`}>
              <thead><tr><th>{DIMENSIONS.find(d => d[0] === dimension)[1]}</th><th>Annual income</th><th>Share</th><th className="ic-bar-col" aria-hidden="true" /><th>Holdings</th></tr></thead>
              <tbody>
                {grouped.groups.map(g => {
                  const expanded = open === g.key
                  return (
                    <Fragment key={g.key}>
                      <tr className="ic-row" onClick={() => setOpen(expanded ? null : g.key)} aria-expanded={expanded}>
                        <th scope="row">{dimension !== 'holding' && <span className="ic-caret">{expanded ? '▾' : '▸'}</span>}{g.key}</th>
                        <td>{money(g.income)}</td>
                        <td>{pct(g.share)}</td>
                        <td className="ic-bar-col"><span className="ic-bar" style={{ width: `${Math.max(1, g.share / (grouped.largest.share || 1) * 100)}%` }} /></td>
                        <td>{g.holdings.length}</td>
                      </tr>
                      {expanded && dimension !== 'holding' && (
                        <tr className="ic-detail"><td colSpan={5}>
                          {g.holdings.map(h => (
                            <span key={h.ticker}>{h.ticker} · {money(h.income)}{h.weight < 0.999 ? ` (${pct(h.weight, 0)} of its income)` : ''}</span>
                          ))}
                        </td></tr>
                      )}
                    </Fragment>
                  )
                })}
              </tbody>
            </table>
          </div>
        </>}
      </div>
    </div>
  )
}
