import React, { useState, useEffect, useCallback, useRef } from 'react'
import { useTheme } from '../context/ThemeContext'
import { themedPlotlyLayout } from '../utils/chartTheme'
import Plot from '../components/ThemedPlot'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { useLocation, Link } from 'react-router-dom'
import { formatMoney } from '../utils/money'

const SIM_PERIODS = [
  { label: '6mo', value: '6mo' },
  { label: '1yr', value: '1y' },
  { label: '2yr', value: '2y' },
]

const REGIME_PERIODS = [
  { label: '1yr', value: '1y' },
  { label: '2yr', value: '2y' },
  { label: '3yr', value: '3y' },
]

// Correlation here measures overlap, so the scale only darkens: more color =
// more alike. It is anchored to the threshold the clusters were built at.
function overlapLevel(v, threshold) {
  if (v == null) return null
  if (v >= 0.95) return { mix: 85, label: 'Near duplicate (0.95 or higher)' }
  if (v >= 0.9) return { mix: 60, label: 'Very high overlap (0.90 to 0.95)' }
  if (v >= threshold) return { mix: 38, label: `Above your ${threshold.toFixed(2)} threshold` }
  return { mix: 14, label: `Below your ${threshold.toFixed(2)} threshold` }
}

function overlapBadgeStyle(v, threshold) {
  const level = overlapLevel(v, threshold)
  if (!level) return null
  return {
    display: 'inline-block', minWidth: '2.9rem', padding: '0.12rem 0.45rem', borderRadius: 4,
    background: `color-mix(in srgb, var(--warning) ${level.mix}%, transparent)`,
    border: '1px solid color-mix(in srgb, var(--warning) 70%, transparent)',
    color: 'var(--text)', fontWeight: 600, fontSize: '0.82rem', textAlign: 'center',
  }
}

function OverlapBadge({ value, threshold, title }) {
  const style = overlapBadgeStyle(value, threshold)
  if (!style) return '—'
  const level = overlapLevel(value, threshold)
  return <span style={style} title={title ? `${title}\n${level.label}` : level.label}>{fmtNum(value)}</span>
}

function pctColor(v) {
  if (v == null) return 'var(--text-dim)'
  return v >= 0 ? 'var(--p-4caf50)' : 'var(--p-f44336)'
}

function fmt$(v) {
  return formatMoney(v)
}

function fmtPct(v) {
  if (v == null) return '—'
  return (v >= 0 ? '+' : '') + Number(v).toFixed(2) + '%'
}

// Yield is a level, not a change, so it has no sign.
function fmtYield(v) {
  if (v == null) return '—'
  return Number(v).toFixed(2) + '%'
}

function fmtNum(v, dec = 2) {
  if (v == null) return '—'
  return Number(v).toFixed(dec)
}

function monthsBetween(start) {
  const days = (Date.now() - new Date(start + 'T00:00:00').getTime()) / 86400000
  return Math.max(1, Math.round(days / 30.44))
}

// Sell one fund into the cluster's best full-year performer. When the fund
// being sold is that performer, the next best takes its place; with no
// comparable returns, the largest other holding.
function buyTargetFor(cluster, sell) {
  if (cluster.best_return_ticker && cluster.best_return_ticker !== sell) return cluster.best_return_ticker
  const others = (cluster.tickers || []).filter(m => m.ticker !== sell)
  const ranked = others
    .filter(m => m.total_return != null && m.return_partial === false)
    .sort((a, b) => b.total_return - a.total_return)
  return (ranked[0] || others[0])?.ticker || ''
}

// Ranked the way the default is picked: full-year returns best first, then
// shorter histories, then funds with no return.
function byReturn(a, b) {
  const rank = m => (m.total_return == null ? 2 : m.return_partial ? 1 : 0)
  return rank(a) - rank(b) || (b.total_return ?? 0) - (a.total_return ?? 0) || a.ticker.localeCompare(b.ticker)
}

function buyOptionLabel(m, { best, isDefault }) {
  const ret = m.total_return == null ? 'no 1Y return' : `${fmtPct(m.total_return)}${m.return_partial ? '*' : ''}`
  return `${m.ticker} · ${ret}${best ? ' · BEST' : ''}${isDefault ? ' (default)' : ''}`
}

// "Simulate → X" sells this row's fund into the default pick; the ▾ next to
// it lists every other holding (this cluster first) to buy into instead.
function SimulateControl({ sell, cluster, otherHoldings, onSimulate }) {
  const defaultBuy = buyTargetFor(cluster, sell)
  const clusterOptions = (cluster.tickers || []).filter(m => m.ticker !== sell).sort(byReturn)
  const inCluster = new Set(clusterOptions.map(m => m.ticker).concat(sell))
  const otherOptions = otherHoldings.filter(m => !inCluster.has(m.ticker)).sort(byReturn)
  const option = m => (
    <option key={m.ticker} value={m.ticker}>
      {buyOptionLabel(m, { best: m.ticker === cluster.best_return_ticker, isDefault: m.ticker === defaultBuy })}
    </option>
  )
  const part = { fontSize: '0.76rem', whiteSpace: 'nowrap', lineHeight: 1.4 }
  return (
    <span style={{ display: 'inline-flex', alignItems: 'stretch' }}>
      <button type="button" className="btn btn-secondary"
        onClick={() => onSimulate(sell, defaultBuy)}
        title={defaultBuy ? `Open the simulator: sell ${sell}, buy ${defaultBuy}` : `Open the simulator: sell ${sell}`}
        style={{ ...part, padding: '0.15rem 0.5rem', borderTopRightRadius: 0, borderBottomRightRadius: 0 }}>
        Simulate → {defaultBuy || '…'}
      </button>
      {/* A native select sits invisibly over the caret, so the list opens
          above the card instead of being clipped by it. */}
      <span className="btn btn-secondary" title={`Choose what to buy instead of ${sell}`}
        style={{
          ...part, position: 'relative', padding: '0.15rem 0.4rem', marginLeft: 1,
          borderTopLeftRadius: 0, borderBottomLeftRadius: 0,
        }}>
        ▾
        <select value="" aria-label={`Choose what to buy instead of ${sell}`}
          onChange={e => { if (e.target.value) onSimulate(sell, e.target.value) }}
          style={{ position: 'absolute', inset: 0, width: '100%', opacity: 0, cursor: 'pointer' }}>
          <option value="" disabled>Sell {sell} and buy…</option>
          <optgroup label="This cluster">{clusterOptions.map(option)}</optgroup>
          {otherOptions.length > 0 && <optgroup label="Other holdings">{otherOptions.map(option)}</optgroup>}
        </select>
      </span>
    </span>
  )
}

// One set of column widths for every table on the tab, so values line up
// from card to card. Description takes what is left, and the table stops at
// OVERLAP_MAX_WIDTH so numbers stay next to the names on wide screens.
// Widths: Ticker, Description, Shares, Value, Monthly Income, Yield,
// 1Y Total Return, Correlation, then Simulate / Nearest Cluster.
const OVERLAP_COLS = ['5rem', undefined, '6.5rem', '7rem', '7rem', '5rem', '7.5rem', '6.5rem', '11rem']
const OVERLAP_MAX_WIDTH = '82.5rem'

// Shares held across every portfolio in view (an Owner sums its members).
// Whole shares show no decimals; fractional shares show up to 4.
function fmtShares(v) {
  if (v == null) return '—'
  return Number(v).toLocaleString(undefined, { maximumFractionDigits: 4 })
}

function OverlapColGroup() {
  return (
    <colgroup>
      {OVERLAP_COLS.map((w, i) => <col key={i} style={w ? { width: w } : undefined} />)}
    </colgroup>
  )
}

// Card header whose right edge lines up with the table's last column.
function OverlapCardHeader({ background, borderColor, children }) {
  return (
    <div style={{ padding: '0.6rem', background, borderBottom: `1px solid ${borderColor}` }}>
      <div style={{
        maxWidth: `calc(${OVERLAP_MAX_WIDTH} - 1.2rem)`,
        display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '1rem', flexWrap: 'wrap',
      }}>
        {children}
      </div>
    </div>
  )
}

const CORR_HELP = "Average correlation of this fund's daily total returns with each other fund in its cluster over the last year. 1.00 means they move identically; darker means more overlap."
const SHARES_HELP = 'Shares held in the portfolio you are viewing. An Owner view adds up the shares from every portfolio it includes.'
const RETURN_HELP = '1-year total return, distributions reinvested. Funds with less than a year of history show a shorter period and are not ranked.'

function TotalReturnCell({ m, best }) {
  if (m.total_return == null) return <td style={{ ...tdStyle, textAlign: 'right', color: 'var(--text-dim)' }}>—</td>
  const partial = m.return_partial
  const title = partial
    ? `Since ${m.return_start} (${monthsBetween(m.return_start)} months): shorter than the 1-year window, so it is not ranked.`
    : best ? 'Best full-year total return in this cluster.' : `Since ${m.return_start}.`
  return (
    <td style={{ ...tdStyle, textAlign: 'right', whiteSpace: 'nowrap' }} title={title}>
      {best && (
        <span style={{
          fontSize: '0.7rem', fontWeight: 700, marginRight: '0.35rem', padding: '0.05rem 0.3rem',
          borderRadius: 3, color: 'var(--p-4caf50)',
          border: '1px solid color-mix(in srgb, var(--p-4caf50) 60%, transparent)',
        }}>BEST</span>
      )}
      <span style={{ color: partial ? 'var(--text-dim)' : pctColor(m.total_return), fontWeight: best ? 700 : 400 }}>
        {fmtPct(m.total_return)}{partial ? '*' : ''}
      </span>
    </td>
  )
}

function PairMatrix({ cluster, matrix, threshold }) {
  const tickers = (cluster.tickers || []).map(m => m.ticker)
  const pairs = []
  tickers.forEach((a, i) => tickers.slice(i + 1).forEach(b => {
    const v = matrix?.[a]?.[b]
    if (v != null) pairs.push({ a, b, v })
  }))
  if (!pairs.length) return null
  pairs.sort((x, y) => y.v - x.v)
  const closest = pairs[0]
  const loosest = pairs[pairs.length - 1]
  const cell = { padding: '0.25rem 0.35rem', textAlign: 'center', fontSize: '0.78rem' }
  return (
    <div style={{ padding: '0.6rem 1rem 0.9rem', borderTop: '1px solid var(--p-2a3a4e)' }}>
      <div style={{ color: 'var(--text-dim)', fontSize: '0.8rem', marginBottom: '0.5rem' }}>
        Pair correlations, daily total returns over the last year.
        {' '}Closest: <strong style={{ color: 'var(--text)' }}>{closest.a} &amp; {closest.b}</strong> ({fmtNum(closest.v)})
        {pairs.length > 1 && (
          <>{' · '}Loosest: <strong style={{ color: 'var(--text)' }}>{loosest.a} &amp; {loosest.b}</strong> ({fmtNum(loosest.v)})</>
        )}
      </div>
      <div style={{ overflowX: 'auto' }}>
        <table style={{ borderCollapse: 'separate', borderSpacing: 2, width: 'auto' }}>
          <thead>
            <tr>
              <th style={{ ...cell, position: 'static', background: 'transparent' }} />
              {tickers.map(t => (
                <th key={t} style={{ ...cell, position: 'static', background: 'transparent', color: 'var(--text-dim)' }}>{t}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {tickers.map((a, i) => (
              <tr key={a}>
                <th style={{ ...cell, position: 'static', background: 'transparent', color: 'var(--text-dim)', textAlign: 'right' }}>{a}</th>
                {tickers.map((b, j) => {
                  if (i === j) return <td key={b} style={{ ...cell, color: 'var(--text-dim)' }}>—</td>
                  const v = matrix?.[a]?.[b]
                  const level = overlapLevel(v, threshold)
                  return (
                    <td key={b} title={v == null ? 'No overlapping history' : `${a} & ${b}: ${fmtNum(v)}\n${level.label}`}
                      style={{
                        ...cell, minWidth: '3.2rem', borderRadius: 3, color: 'var(--text)',
                        background: level ? `color-mix(in srgb, var(--warning) ${level.mix}%, transparent)` : 'transparent',
                      }}>
                      {v == null ? '—' : fmtNum(v)}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

// ─── Tab 1: Overlap Map ────────────────────────────────────────────────────────

function OverlapTab({ pf, onSimulate }) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)
  const [threshold, setThreshold] = useState(0.80)
  const [analyzedAt, setAnalyzedAt] = useState(null)
  const [openPairs, setOpenPairs] = useState(() => new Set())
  const clusterRefs = useRef({})

  const analyze = () => {
    const runThreshold = threshold
    setLoading(true)
    setError(null)
    setResult(null)
    setOpenPairs(new Set())
    pf('/api/consolidation/clusters', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ threshold: runThreshold }),
    })
      .then(r => r.json())
      .then(d => {
        if (d.error) { setError(d.error); return }
        setResult(d)
        setAnalyzedAt(runThreshold)
      })
      .catch(e => setError('Request failed: ' + e.message))
      .finally(() => setLoading(false))
  }

  const togglePairs = (clusterId) => setOpenPairs(prev => {
    const next = new Set(prev)
    if (next.has(clusterId)) next.delete(clusterId)
    else next.add(clusterId)
    return next
  })

  const scrollToCluster = (clusterId) => {
    clusterRefs.current[clusterId]?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  const clusters = result?.clusters || []
  const unclustered = result?.unclustered || []
  const allHoldings = [...clusters.flatMap(c => c.tickers || []), ...unclustered]
  const clusteredCount = clusters.reduce((s, c) => s + (c.tickers?.length || 0), 0)
  const clusteredValue = clusters.reduce((s, c) => s + (c.total_value || 0), 0)
  const holdingsValue = result?.holdings_value || 0
  const clusteredShare = holdingsValue > 0 ? clusteredValue / holdingsValue * 100 : null
  const runThreshold = analyzedAt ?? threshold
  const thresholdChanged = result && analyzedAt != null && analyzedAt !== threshold
  const hasPartial = allHoldings.some(m => m.return_partial)

  const headerCells = (lastLabel, lastTitle) => (
    <tr style={{ borderBottom: '1px solid var(--p-2a3a4e)' }}>
      <th style={thStyle}>Ticker</th>
      <th style={thStyle}>Description</th>
      <th style={{ ...thStyle, textAlign: 'right', cursor: 'help' }} title={SHARES_HELP}>Shares</th>
      <th style={{ ...thStyle, textAlign: 'right' }}>Value</th>
      <th style={{ ...thStyle, textAlign: 'right' }}>Monthly Income</th>
      <th style={{ ...thStyle, textAlign: 'right' }}>Yield</th>
      <th style={{ ...thStyle, textAlign: 'right', cursor: 'help' }} title={RETURN_HELP}>1Y Total Return</th>
      <th style={{ ...thStyle, textAlign: 'center', cursor: 'help' }} title={lastTitle}>Correlation</th>
      <th style={thStyle}>{lastLabel}</th>
    </tr>
  )

  const leadingCells = (m, best) => (
    <>
      <td style={{ ...tdStyle, fontWeight: 600, color: 'var(--accent-bright)' }}>{m.ticker}</td>
      <td style={{ ...tdStyle, ...ellipsis }} title={m.description || undefined}>{m.description || '—'}</td>
      <td style={{ ...tdStyle, textAlign: 'right' }}>{fmtShares(m.quantity)}</td>
      <td style={{ ...tdStyle, textAlign: 'right' }}>{fmt$(m.current_value)}</td>
      <td style={{ ...tdStyle, textAlign: 'right' }}>{fmt$(m.monthly_income)}</td>
      <td style={{ ...tdStyle, textAlign: 'right' }}>{fmtYield(m.current_yield)}</td>
      <TotalReturnCell m={m} best={best} />
    </>
  )

  return (
    <>
      <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem' }}>
        <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', flexWrap: 'wrap' }}>
          <button className="btn btn-primary" onClick={analyze} disabled={loading}
            style={{ padding: '0.4rem 1.2rem', fontWeight: 600 }}>
            {loading ? 'Analyzing...' : 'Analyze Overlap'}
          </button>
          <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', color: 'var(--p-aab4be)', fontSize: '0.85rem' }}>
            Correlation Threshold:
            <input type="range" min="0.50" max="0.95" step="0.05" value={threshold}
              onChange={e => setThreshold(parseFloat(e.target.value))}
              style={{ width: 120 }} />
            <span style={{ color: 'var(--accent-bright)', fontWeight: 600, minWidth: '2.5rem' }}>{threshold.toFixed(2)}</span>
          </label>
          {thresholdChanged && !loading && (
            <span style={{ color: 'var(--warning)', fontSize: '0.8rem' }}>
              Showing clusters at {analyzedAt.toFixed(2)}. Click Analyze Overlap to regroup at {threshold.toFixed(2)}.
            </span>
          )}
        </div>
      </div>

      {error && <div className="alert alert-error" style={{ marginBottom: '1rem' }}>{error}</div>}

      {loading && (
        <div style={{ textAlign: 'center', padding: '2rem' }}>
          <span className="spinner" />
        </div>
      )}

      {result && !loading && (
        <>
          <p style={{ color: 'var(--text-dim)', fontSize: '0.8rem', margin: '0 0 0.5rem', lineHeight: 1.5 }}>
            Holdings are grouped by how closely their daily total returns moved over the last year. Funds in the same
            cluster rise and fall together, so holding several adds little diversification. Correlation is shaded
            darker the more alike a fund is to the rest of its cluster. BEST marks the highest full-year total return
            in each cluster, and Simulate sells a fund into it. Lower the threshold to catch weaker overlaps.
          </p>
          {/* Summary bar */}
          <div className="card" style={{
            padding: '0.6rem 1rem', marginBottom: '1rem',
            display: 'flex', gap: '1.5rem', alignItems: 'center', flexWrap: 'wrap',
          }}>
            <span style={{ color: 'var(--accent)', fontWeight: 600 }}>
              {clusters.length} cluster{clusters.length !== 1 ? 's' : ''} found
            </span>
            <span style={{ color: 'var(--warning)', fontWeight: 600 }}>
              {clusteredCount} funds overlap
            </span>
            {clusteredShare != null && (
              <span style={{ color: 'var(--warning)', fontWeight: 600 }}>
                {fmt$(clusteredValue)} in clusters ({clusteredShare.toFixed(1)}% of holdings)
              </span>
            )}
            <span style={{ color: 'var(--p-4caf50)', fontWeight: 600 }}>
              {unclustered.length} with no close match
            </span>
          </div>

          {/* Cluster cards */}
          {clusters.map((cluster, ci) => {
            const id = cluster.cluster_id ?? ci + 1
            const pairsOpen = openPairs.has(id)
            return (
              <div key={id} ref={el => { clusterRefs.current[id] = el }} className="card"
                style={{ padding: '0', marginBottom: '1rem', overflow: 'hidden', scrollMarginTop: '1rem' }}>
                <OverlapCardHeader background="var(--border)" borderColor="var(--p-1a4a8a)">
                  <span style={{ color: 'var(--accent-2)', fontWeight: 600 }}>
                    {cluster.underlying || `Cluster ${ci + 1}`}
                    <span style={{ color: 'var(--text-dim)', fontWeight: 400, marginLeft: '0.5rem', fontSize: '0.85rem' }}>
                      — {cluster.tickers?.length || 0} funds
                    </span>
                  </span>
                  <span style={{ display: 'flex', alignItems: 'center', gap: '1rem', fontSize: '0.82rem' }}>
                    {cluster.share_of_holdings != null && (
                      <span style={{ color: 'var(--text-dim)' }}>
                        <strong style={{ color: 'var(--text)' }}>{cluster.share_of_holdings.toFixed(1)}%</strong> of holdings
                      </span>
                    )}
                    <button type="button" className="btn btn-secondary" onClick={() => togglePairs(id)}
                      aria-expanded={pairsOpen}
                      style={{ padding: '0.2rem 0.6rem', fontSize: '0.78rem' }}>
                      {pairsOpen ? '▾' : '▸'} Pair correlations
                    </button>
                  </span>
                </OverlapCardHeader>
                <div style={{ overflowX: 'auto' }}>
                  <table style={tableStyle}>
                    <OverlapColGroup />
                    <thead>{headerCells('', CORR_HELP)}</thead>
                    <tbody>
                      {cluster.tickers?.map(m => (
                        <tr key={m.ticker} style={{ borderBottom: '1px solid var(--p-1a2a3e)' }}>
                          {leadingCells(m, m.ticker === cluster.best_return_ticker)}
                          <td style={{ ...tdStyle, textAlign: 'center' }}>
                            <OverlapBadge value={m.correlation_to_group} threshold={runThreshold} />
                          </td>
                          <td style={{ ...tdStyle, textAlign: 'left' }}>
                            <SimulateControl sell={m.ticker} cluster={cluster}
                              otherHoldings={allHoldings} onSimulate={onSimulate} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                    <tfoot>
                      <tr style={{ borderTop: '2px solid var(--p-2a3a4e)' }}>
                        <td style={{ ...tdStyle, fontWeight: 600, color: 'var(--accent-2)' }} colSpan={2}>Totals</td>
                        <td style={tdStyle}></td>
                        <td style={{ ...tdStyle, textAlign: 'right', fontWeight: 600, color: 'var(--accent-2)' }}>
                          {fmt$(cluster.total_value)}
                        </td>
                        <td style={{ ...tdStyle, textAlign: 'right', fontWeight: 600, color: 'var(--accent-2)' }}>
                          {fmt$(cluster.total_monthly_income)}
                        </td>
                        <td style={{ ...tdStyle, textAlign: 'right', fontWeight: 600, color: 'var(--accent-2)' }}
                          title="Blended yield: the cluster's monthly income x 12 over its value">
                          {fmtYield(cluster.blended_yield)}
                        </td>
                        <td style={tdStyle}></td>
                        <td style={{ ...tdStyle, textAlign: 'center', fontWeight: 600, color: 'var(--accent-2)', whiteSpace: 'nowrap' }}
                          title="Average of every pair's correlation in this cluster">
                          avg {fmtNum(cluster.avg_correlation)}
                        </td>
                        <td style={tdStyle}></td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
                {pairsOpen && (
                  <PairMatrix cluster={cluster} matrix={result.correlation_matrix} threshold={runThreshold} />
                )}
              </div>
            )
          })}

          {/* Unclustered tickers */}
          {unclustered.length > 0 && (
            <div className="card" style={{ padding: '0', marginBottom: '1rem', overflow: 'hidden' }}>
              <OverlapCardHeader background="var(--p-2a2a3e)" borderColor="var(--p-3a3a5c)">
                <span style={{ color: 'var(--p-aaa)', fontWeight: 600 }}>
                  No Close Match
                  <span style={{ fontWeight: 400, marginLeft: '0.5rem', fontSize: '0.85rem' }}>
                    — {unclustered.length} funds in no cluster at the {runThreshold.toFixed(2)} threshold
                  </span>
                </span>
              </OverlapCardHeader>
              <div style={{ overflowX: 'auto' }}>
                <table style={tableStyle}>
                  <OverlapColGroup />
                  <thead>
                    {headerCells('Nearest Cluster',
                      'Average correlation with the funds of the nearest cluster over the last year.')}
                  </thead>
                  <tbody>
                    {unclustered.map(m => (
                      <tr key={m.ticker} style={{ borderBottom: '1px solid var(--p-1a2a3e)' }}>
                        {leadingCells(m, false)}
                        <td style={{ ...tdStyle, textAlign: 'center' }}>
                          {m.nearest_correlation != null
                            ? <OverlapBadge value={m.nearest_correlation} threshold={runThreshold} />
                            : '—'}
                        </td>
                        <td style={{ ...tdStyle, ...ellipsis }} title={m.nearest_cluster || undefined}>
                          {m.nearest_cluster_id != null ? (
                            <button type="button" onClick={() => scrollToCluster(m.nearest_cluster_id)}
                              style={linkButtonStyle}>
                              {m.nearest_cluster}
                            </button>
                          ) : (m.nearest_cluster || '—')}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {hasPartial && (
            <p style={{ color: 'var(--text-dim)', fontSize: '0.78rem', margin: '0 0 1rem' }}>
              * Less than a year of price history: the return covers a shorter period and is not ranked.
            </p>
          )}
        </>
      )}
    </>
  )
}

// ─── Tab 2: Consolidation Simulator ────────────────────────────────────────────

function SimulatorTab({ pf, holdings, preselectedSell, preselectedBuy }) {
  const [sellTicker, setSellTicker] = useState('')
  const [buyTicker, setBuyTicker] = useState('')
  const [period, setPeriod] = useState('1y')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)

  // Apply the sell/buy pair chosen on the Overlap tab (or a deep link)
  useEffect(() => {
    if (preselectedSell) setSellTicker(preselectedSell)
    if (preselectedBuy) setBuyTicker(preselectedBuy)
  }, [preselectedSell, preselectedBuy])

  const simulate = () => {
    if (!sellTicker || !buyTicker) { setError('Select both Sell and Buy Into tickers.'); return }
    if (sellTicker === buyTicker) { setError('Sell and Buy Into tickers must be different.'); return }
    setLoading(true)
    setError(null)
    setResult(null)
    pf('/api/consolidation/simulate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sell_ticker: sellTicker, buy_ticker: buyTicker, period }),
    })
      .then(r => r.json())
      .then(d => {
        if (d.error) { setError(d.error); return }
        setResult(d)
      })
      .catch(e => setError('Request failed: ' + e.message))
      .finally(() => setLoading(false))
  }

  const tickers = holdings.map(h => h.ticker).sort()

  return (
    <>
      <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem' }}>
        <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'center', flexWrap: 'wrap' }}>
          <label style={{ color: 'var(--text-dim)', fontSize: '0.85rem' }}>Sell:</label>
          <select value={sellTicker} onChange={e => setSellTicker(e.target.value)} style={selectStyle}>
            <option value="">— Select —</option>
            {tickers.map(t => <option key={t} value={t}>{t}</option>)}
          </select>

          <label style={{ color: 'var(--text-dim)', fontSize: '0.85rem' }}>Buy Into:</label>
          <select value={buyTicker} onChange={e => setBuyTicker(e.target.value)} style={selectStyle}>
            <option value="">— Select —</option>
            {tickers.map(t => <option key={t} value={t}>{t}</option>)}
          </select>

          <span style={{ color: 'var(--p-556677)', margin: '0 0.2rem' }}>|</span>

          <span style={{ color: 'var(--text-dim)', fontSize: '0.82rem' }}>Period:</span>
          {SIM_PERIODS.map(p => (
            <button
              key={p.value}
              onClick={() => setPeriod(p.value)}
              style={{
                padding: '0.25rem 0.6rem', borderRadius: 4, cursor: 'pointer',
                border: period === p.value ? '1px solid var(--accent)' : '1px solid var(--p-3a3a5c)',
                background: period === p.value ? 'var(--p-1a3a5c)' : 'var(--bg)',
                color: period === p.value ? 'var(--accent)' : 'var(--text-dim)',
                fontSize: '0.82rem', fontWeight: period === p.value ? 600 : 400,
              }}
            >{p.label}</button>
          ))}

          <span style={{ color: 'var(--p-556677)', margin: '0 0.2rem' }}>|</span>

          <button className="btn btn-success" onClick={simulate} disabled={loading || !sellTicker || !buyTicker}
            style={{ padding: '0.4rem 1.2rem', fontWeight: 600 }}>
            {loading ? 'Simulating...' : 'Simulate'}
          </button>
        </div>
      </div>

      <div style={{ background: 'var(--p-0d1b2a)', border: '1px solid var(--p-1a3a5c)', borderRadius: 6, padding: '0.5rem 1rem', marginBottom: '0.75rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
        <span style={{ color: 'var(--text-dim-2)', fontSize: '0.8rem' }}>Check how macro conditions affect this trade:</span>
        <Link to="/macro-dashboard" style={{ color: 'var(--accent)', fontSize: '0.8rem', textDecoration: 'none', fontWeight: 600 }}>Macro Regime Dashboard →</Link>
      </div>

      {error && <div className="alert alert-error" style={{ marginBottom: '1rem' }}>{error}</div>}

      {loading && (
        <div style={{ textAlign: 'center', padding: '2rem' }}>
          <span className="spinner" />
        </div>
      )}

      {result && !loading && (
        <>
          <p style={{ color: 'var(--text-dim)', fontSize: '0.8rem', margin: '0 0 0.5rem' }}>
            What happens if you sell one holding and move the proceeds into another.
            Before = current combined position. After = consolidated into the Buy ticker.
          </p>
          {/* Before vs After cards */}
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '1rem', marginBottom: '1rem' }}>
            <CompareCard label="Portfolio Value"
              before={(result.sell?.current_value || 0) + (result.buy?.current_value || 0)}
              after={result.after_consolidation?.new_total_value}
              format="$" />
            <CompareCard label="Monthly Income"
              before={(result.sell?.monthly_income || 0) + (result.buy?.monthly_income || 0)}
              after={result.after_consolidation?.new_monthly_income}
              format="$" />
            <CompareCard label="Yield"
              before={((result.sell?.current_yield || 0) + (result.buy?.current_yield || 0)) / 2}
              after={result.after_consolidation?.new_yield}
              format="yield" />
          </div>

          {/* Income change highlight */}
          {result.after_consolidation?.income_change != null && (
            <div className="card" style={{
              padding: '0.6rem 1rem', marginBottom: '1rem', textAlign: 'center',
              border: `1px solid ${result.after_consolidation.income_change >= 0 ? 'var(--success-solid)' : 'var(--danger-solid)'}`,
            }}>
              <span style={{ fontSize: '1.1rem', fontWeight: 700, color: pctColor(result.after_consolidation.income_change) }}>
                Income Change: {result.after_consolidation.income_change >= 0 ? '+' : ''}{fmt$(result.after_consolidation.income_change)}
              </span>
              <span style={{ color: pctColor(result.after_consolidation.income_change_pct), marginLeft: '1rem', fontWeight: 600 }}>
                ({fmtPct(result.after_consolidation.income_change_pct)})
              </span>
            </div>
          )}

          {/* Performance comparison table */}
          {result.performance_comparison && (
            <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem', overflowX: 'auto' }}>
              <h3 style={{ color: 'var(--accent-2)', margin: '0 0 0.2rem', fontSize: '0.95rem' }}>Historical Performance Comparison</h3>
              <p style={{ color: 'var(--text-dim)', fontSize: '0.78rem', margin: '0 0 0.5rem' }}>
                {result.history?.start
                  ? `Shared trading dates ${result.history.start} to ${result.history.end}. Total return includes reinvested distributions.`
                  : 'Historical performance over the shared trading dates in the selected period.'}
              </p>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.85rem' }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid var(--p-2a3a4e)' }}>
                    <th style={thStyle}>Metric</th>
                    <th style={{ ...thStyle, textAlign: 'right' }}>{sellTicker} (Sell)</th>
                    <th style={{ ...thStyle, textAlign: 'right' }}>{buyTicker} (Buy Into)</th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    { key: 'total_return', label: 'Total Return' },
                    { key: 'price_return', label: 'Price Return' },
                    { key: 'volatility', label: 'Volatility' },
                    { key: 'max_drawdown', label: 'Max Drawdown' },
                    { key: 'sharpe', label: 'Sharpe Ratio' },
                  ].map(({ key, label }) => (
                    <tr key={key} style={{ borderBottom: '1px solid var(--p-1a2a3e)' }}>
                      <td style={{ ...tdStyle, color: 'var(--p-aaa)' }}>{label}</td>
                      <td style={{ ...tdStyle, textAlign: 'right', color: pctColor(result.performance_comparison.sell_ticker?.[key]) }}>
                        {key === 'sharpe' ? fmtNum(result.performance_comparison.sell_ticker?.[key]) : fmtPct(result.performance_comparison.sell_ticker?.[key])}
                      </td>
                      <td style={{ ...tdStyle, textAlign: 'right', color: pctColor(result.performance_comparison.buy_ticker?.[key]) }}>
                        {key === 'sharpe' ? fmtNum(result.performance_comparison.buy_ticker?.[key]) : fmtPct(result.performance_comparison.buy_ticker?.[key])}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* Plotly chart */}
          {result.history?.dates?.length > 0 && (
            <div className="card" style={{ padding: '0.75rem 1rem' }}>
              <Plot
                data={[
                  { x: result.history.dates, y: result.history.sell_total_return, name: `${sellTicker} Total Return`, type: 'scatter', mode: 'lines', line: { color: '#ef5350' } },
                  { x: result.history.dates, y: result.history.buy_total_return, name: `${buyTicker} Total Return`, type: 'scatter', mode: 'lines', line: { color: '#4caf50' } },
                  { x: result.history.dates, y: result.history.sell_price_return, name: `${sellTicker} Price Only`, type: 'scatter', mode: 'lines', line: { color: '#ef5350', dash: 'dot' } },
                  { x: result.history.dates, y: result.history.buy_price_return, name: `${buyTicker} Price Only`, type: 'scatter', mode: 'lines', line: { color: '#4caf50', dash: 'dot' } },
                ]}
                layout={{
                  title: { text: 'Total Return Comparison', font: { color: '#ccc' } },
                  paper_bgcolor: 'transparent', plot_bgcolor: 'transparent',
                  xaxis: { gridcolor: '#2a3a4e', color: '#8899aa' },
                  yaxis: { gridcolor: '#2a3a4e', color: '#8899aa', ticksuffix: '%' },
                  legend: { font: { color: '#aaa' } },
                  margin: { t: 40, b: 40, l: 50, r: 20 },
                  height: 350,
                }}
                config={{ responsive: true, displayModeBar: false }}
                style={{ width: '100%' }}
              />
            </div>
          )}
        </>
      )}
    </>
  )
}

function CompareCard({ label, before, after, format }) {
  const display = (v) => {
    if (v == null) return '—'
    if (format === '$') return fmt$(v)
    if (format === 'yield') return v.toFixed(2) + '%'
    return fmtPct(v)
  }
  const diffDisplay = (d) => {
    if (d == null) return null
    if (format === '$') return fmt$(d)
    if (format === 'yield') return (d >= 0 ? '+' : '') + d.toFixed(2) + '%'
    return fmtPct(d)
  }
  const diff = (before != null && after != null) ? after - before : null

  return (
    <div className="card" style={{ padding: '0.75rem 1rem', textAlign: 'center' }}>
      <div style={{ color: 'var(--text-dim)', fontSize: '0.78rem', marginBottom: '0.3rem', textTransform: 'uppercase', letterSpacing: '0.5px' }}>
        {label}
      </div>
      <div style={{ display: 'flex', justifyContent: 'center', gap: '1.5rem', alignItems: 'baseline' }}>
        <div>
          <div style={{ color: 'var(--p-aaa)', fontSize: '0.72rem' }}>Before</div>
          <div style={{ fontSize: '1.1rem', fontWeight: 600, color: 'var(--text)' }}>{display(before)}</div>
        </div>
        <div style={{ color: 'var(--p-556677)', fontSize: '1.2rem' }}>&rarr;</div>
        <div>
          <div style={{ color: 'var(--p-aaa)', fontSize: '0.72rem' }}>After</div>
          <div style={{ fontSize: '1.1rem', fontWeight: 600, color: 'var(--text)' }}>{display(after)}</div>
        </div>
      </div>
      {diff != null && (
        <div style={{ marginTop: '0.3rem', fontSize: '0.82rem', fontWeight: 600, color: pctColor(diff) }}>
          {diffDisplay(diff)}
        </div>
      )}
    </div>
  )
}

// ─── Tab 3: Market Regime Analysis ─────────────────────────────────────────────

function RegimeTab({ pf, holdings }) {
  const { isDark } = useTheme()
  const [selected, setSelected] = useState([])
  const [period, setPeriod] = useState('2y')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)
  const [showPicker, setShowPicker] = useState(false)
  // Refs, not id lookups: Split View can mount this page in both panes, and an
  // id lookup returns the other pane's element.
  const timelineRef = useRef(null)
  const regimeBarRef = useRef(null)

  const toggleTicker = (t) => {
    setSelected(prev => prev.includes(t) ? prev.filter(x => x !== t) : [...prev, t])
  }

  const selectAll = () => {
    setSelected(holdings.map(h => h.ticker))
  }

  const clearAll = () => {
    setSelected([])
  }

  const analyze = () => {
    if (selected.length < 1) { setError('Select at least 1 ticker.'); return }
    setLoading(true)
    setError(null)
    setResult(null)
    pf('/api/consolidation/regimes', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tickers: selected, period }),
    })
      .then(r => r.json())
      .then(d => {
        if (d.error) { setError(d.error); return }

        // Transform ticker_performance dict into table array
        const table = d.ticker_performance
          ? Object.entries(d.ticker_performance).map(([ticker, regimes]) => ({
              ticker,
              warning: d.data_warnings?.[ticker] || null,
              ...regimes,
            }))
          : null

        // Transform timeline arrays into segment objects
        let timelineSegments = null
        if (d.timeline?.dates?.length) {
          timelineSegments = []
          let cur = { start: d.timeline.dates[0], regime: d.timeline.regime[0] }
          for (let i = 1; i < d.timeline.dates.length; i++) {
            if (d.timeline.regime[i] !== cur.regime) {
              cur.end = d.timeline.dates[i - 1]
              timelineSegments.push(cur)
              cur = { start: d.timeline.dates[i], regime: d.timeline.regime[i] }
            }
          }
          cur.end = d.timeline.dates[d.timeline.dates.length - 1]
          timelineSegments.push(cur)
        }

        // Build bar_chart from ticker_performance
        let bar_chart = null
        if (d.ticker_performance) {
          const tickers = Object.keys(d.ticker_performance)
          const regimes = ['bull', 'bear', 'sideways', 'high_vol']
          const data = {}
          regimes.forEach(r => {
            data[r] = tickers.map(t => d.ticker_performance[t]?.[r]?.total_return ?? null)
          })
          bar_chart = { tickers, regimes, data }
        }

        setResult({ ...d, table, timeline: timelineSegments, bar_chart })
      })
      .catch(e => setError('Request failed: ' + e.message))
      .finally(() => setLoading(false))
  }

  // Plotly regime timeline
  useEffect(() => {
    if (!result?.timeline || !window.Plotly) return
    const el = timelineRef.current
    if (!el) return

    const regimeColors = { bull: '#2e7d32', bear: '#c62828', sideways: '#757575' }

    const shapes = result.timeline.map(seg => ({
      type: 'rect',
      xref: 'x', yref: 'paper',
      x0: seg.start, x1: seg.end,
      y0: 0, y1: 1,
      fillcolor: regimeColors[seg.regime] || '#555',
      opacity: 0.6,
      line: { width: 0 },
    }))

    // dummy trace for legend
    const traces = ['bull', 'bear', 'sideways'].map(regime => ({
      x: [null], y: [null],
      type: 'scatter', mode: 'markers',
      marker: { size: 12, color: regimeColors[regime] },
      name: regime.charAt(0).toUpperCase() + regime.slice(1),
      showlegend: true,
    }))

    window.Plotly.newPlot(el, traces, themedPlotlyLayout({
      template: 'plotly_dark',
      paper_bgcolor: '#0e1117',
      plot_bgcolor: '#0e1117',
      title: { text: 'Market Regime Timeline', font: { size: 14, color: '#e0e8f5' } },
      shapes,
      xaxis: { type: 'date', title: 'Date', range: [result.timeline[0]?.start, result.timeline[result.timeline.length - 1]?.end] },
      yaxis: { visible: false },
      height: 180,
      margin: { l: 40, r: 30, t: 50, b: 50 },
      legend: { orientation: 'h', y: 1.15 },
    }, isDark), { responsive: true })

    return () => { if (el) window.Plotly.purge(el) }
  }, [result, isDark])

  // Plotly grouped bar chart
  useEffect(() => {
    if (!result?.bar_chart || !window.Plotly) return
    const el = regimeBarRef.current
    if (!el) return

    const traces = result.bar_chart.regimes.map(regime => ({
      x: result.bar_chart.tickers,
      y: result.bar_chart.data[regime],
      name: regime.charAt(0).toUpperCase() + regime.slice(1),
      type: 'bar',
      marker: {
        color: regime === 'bull' ? '#4caf50' : regime === 'bear' ? '#ef5350'
          : regime === 'sideways' ? '#9e9e9e' : '#ff9800',
      },
    }))

    window.Plotly.newPlot(el, traces, themedPlotlyLayout({
      template: 'plotly_dark',
      paper_bgcolor: '#0e1117',
      plot_bgcolor: '#0e1117',
      title: { text: 'Total Return by Regime', font: { size: 14, color: '#e0e8f5' } },
      barmode: 'group',
      xaxis: { title: 'Ticker' },
      yaxis: { title: 'Total Return %' },
      height: 400,
      margin: { l: 60, r: 30, t: 50, b: 60 },
      legend: { orientation: 'h', y: -0.2 },
    }, isDark), { responsive: true })

    return () => { if (el) window.Plotly.purge(el) }
  }, [result, isDark])

  const allTickers = holdings.map(h => h.ticker).sort()

  return (
    <>
      <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem' }}>
        <div style={{ display: 'flex', gap: '0.75rem', alignItems: 'center', flexWrap: 'wrap', marginBottom: '0.5rem' }}>
          <button className="btn btn-secondary" onClick={() => setShowPicker(p => !p)}
            style={{ padding: '0.35rem 0.8rem' }}>
            {showPicker ? 'Hide Picker' : 'Select Tickers'} ({selected.length})
          </button>
          <button className="btn" onClick={selectAll} style={{ padding: '0.35rem 0.6rem', color: 'var(--text-dim)', fontSize: '0.82rem' }}>
            Select All
          </button>
          <button className="btn" onClick={clearAll} style={{ padding: '0.35rem 0.6rem', color: 'var(--text-dim)', fontSize: '0.82rem' }}>
            Clear
          </button>

          <span style={{ color: 'var(--p-556677)', margin: '0 0.2rem' }}>|</span>

          <span style={{ color: 'var(--text-dim)', fontSize: '0.82rem' }}>Period:</span>
          {REGIME_PERIODS.map(p => (
            <button
              key={p.value}
              onClick={() => setPeriod(p.value)}
              style={{
                padding: '0.25rem 0.6rem', borderRadius: 4, cursor: 'pointer',
                border: period === p.value ? '1px solid var(--accent)' : '1px solid var(--p-3a3a5c)',
                background: period === p.value ? 'var(--p-1a3a5c)' : 'var(--bg)',
                color: period === p.value ? 'var(--accent)' : 'var(--text-dim)',
                fontSize: '0.82rem', fontWeight: period === p.value ? 600 : 400,
              }}
            >{p.label}</button>
          ))}

          <span style={{ color: 'var(--p-556677)', margin: '0 0.2rem' }}>|</span>

          <button className="btn btn-success" onClick={analyze} disabled={loading || selected.length < 1}
            style={{ padding: '0.4rem 1.2rem', fontWeight: 600 }}>
            {loading ? 'Analyzing...' : 'Analyze'}
          </button>
        </div>

        {/* Ticker picker */}
        {showPicker && (
          <div style={{
            display: 'flex', gap: '0.3rem', flexWrap: 'wrap',
            padding: '0.5rem 0', borderTop: '1px solid var(--p-2a3a4e)', marginTop: '0.3rem',
          }}>
            {allTickers.map(t => (
              <label key={t} style={{
                display: 'inline-flex', alignItems: 'center', gap: 4,
                padding: '0.2rem 0.5rem', borderRadius: 4, cursor: 'pointer',
                background: selected.includes(t) ? 'var(--p-1a3a5c)' : 'var(--bg)',
                border: `1px solid ${selected.includes(t) ? 'var(--accent)' : 'var(--p-3a3a5c)'}`,
                fontSize: '0.82rem', color: selected.includes(t) ? 'var(--accent-bright)' : 'var(--text-dim)',
              }}>
                <input
                  type="checkbox"
                  checked={selected.includes(t)}
                  onChange={() => toggleTicker(t)}
                  style={{ display: 'none' }}
                />
                {t}
              </label>
            ))}
          </div>
        )}

        {/* Selected chips */}
        {selected.length > 0 && !showPicker && (
          <div style={{ display: 'flex', gap: '0.3rem', flexWrap: 'wrap' }}>
            {selected.map(t => (
              <span key={t} style={{
                display: 'inline-flex', alignItems: 'center', gap: 4,
                padding: '0.2rem 0.5rem', background: 'var(--p-1a2a3e)', border: '1px solid var(--p-2a4a6e)',
                borderRadius: 4, fontSize: '0.82rem', color: 'var(--accent-bright)', fontWeight: 600,
              }}>
                {t}
                <button onClick={() => toggleTicker(t)} style={{
                  background: 'none', border: 'none', color: 'var(--neg)', cursor: 'pointer',
                  fontWeight: 700, fontSize: '0.9rem', padding: '0 2px', lineHeight: 1,
                }}>&times;</button>
              </span>
            ))}
          </div>
        )}
      </div>

      {error && <div className="alert alert-error" style={{ marginBottom: '1rem' }}>{error}</div>}

      {loading && (
        <div style={{ textAlign: 'center', padding: '2rem' }}>
          <span className="spinner" />
        </div>
      )}

      <div style={{ background: 'var(--p-0d1b2a)', border: '1px solid var(--p-1a3a5c)', borderRadius: 6, padding: '0.5rem 1rem', marginBottom: '0.75rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
        <span style={{ color: 'var(--text-dim-2)', fontSize: '0.8rem' }}>See how macro conditions affect your portfolio:</span>
        <Link to="/macro-dashboard" style={{ color: 'var(--accent)', fontSize: '0.8rem', textDecoration: 'none', fontWeight: 600 }}>Macro Regime Dashboard →</Link>
      </div>

      {result && !loading && (
        <>
          {/* Regime timeline */}
          {result.timeline && (
            <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem' }}>
              <p style={{ color: 'var(--text-dim)', fontSize: '0.8rem', margin: '0 0 0.3rem' }}>
                Market conditions based on SPY's rolling 3-month return.
                <span style={{ color: 'var(--p-4caf50)', fontWeight: 600 }}> Green</span> = Bull (&gt;5%),
                <span style={{ color: 'var(--neg-2)', fontWeight: 600 }}> Red</span> = Bear (&lt;-5%),
                <span style={{ color: 'var(--p-9e9e9e)', fontWeight: 600 }}> Gray</span> = Sideways.
              </p>
              <div ref={timelineRef} id="regime-timeline" />
            </div>
          )}

          {/* Performance table */}
          {result.table && (
            <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem', overflowX: 'auto' }}>
              <h3 style={{ color: 'var(--accent-2)', margin: '0 0 0.2rem', fontSize: '0.95rem' }}>Performance by Regime</h3>
              <p style={{ color: 'var(--text-dim)', fontSize: '0.8rem', margin: '0 0 0.5rem' }}>
                How each ticker performed during each market condition.
                <strong style={{ color: 'var(--p-aab)' }}> Price</strong> = NAV change,
                <strong style={{ color: 'var(--p-aab)' }}> Income</strong> = dividend return,
                <strong style={{ color: 'var(--p-aab)' }}> Total</strong> = combined,
                <strong style={{ color: 'var(--p-aab)' }}> Max DD</strong> = worst drawdown.
                <span style={{ marginLeft: '0.3rem', padding: '0.1rem 0.4rem', borderRadius: 4, background: 'var(--warning)', color: 'var(--black)', fontSize: '0.7rem', fontWeight: 700 }}>!</span> = limited history.
              </p>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.82rem' }}>
                <thead>
                  <tr style={{ borderBottom: '2px solid var(--p-2a3a4e)' }}>
                    <th style={thStyle} rowSpan={2}>Ticker</th>
                    {['Bull', 'Bear', 'Sideways', 'High Vol'].map(regime => (
                      <th key={regime} style={{ ...thStyle, textAlign: 'center', borderBottom: '1px solid var(--p-2a3a4e)' }} colSpan={4}>
                        <span style={{
                          color: regime === 'Bull' ? 'var(--p-4caf50)' : regime === 'Bear' ? 'var(--neg-2)'
                            : regime === 'High Vol' ? 'var(--p-ff9800)' : 'var(--p-9e9e9e)'
                        }}>{regime}</span>
                      </th>
                    ))}
                  </tr>
                  <tr style={{ borderBottom: '1px solid var(--p-2a3a4e)' }}>
                    {['Bull', 'Bear', 'Sideways', 'High Vol'].map(regime => (
                      <React.Fragment key={regime}>
                        <th style={{ ...thStyle, textAlign: 'right', fontSize: '0.75rem' }}>Price</th>
                        <th style={{ ...thStyle, textAlign: 'right', fontSize: '0.75rem' }}>Income</th>
                        <th style={{ ...thStyle, textAlign: 'right', fontSize: '0.75rem' }}>Total</th>
                        <th style={{ ...thStyle, textAlign: 'right', fontSize: '0.75rem' }}>Max DD</th>
                      </React.Fragment>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {result.table.map((row, ri) => (
                    <tr key={ri} style={{ borderBottom: '1px solid var(--p-1a2a3e)' }}>
                      <td style={{ ...tdStyle, fontWeight: 600, color: 'var(--accent-bright)', whiteSpace: 'nowrap' }}>
                        {row.ticker}
                        {row.warning && (
                          <span style={{
                            marginLeft: '0.4rem', padding: '0.1rem 0.4rem', borderRadius: 4,
                            background: 'var(--warning)', color: 'var(--black)', fontSize: '0.7rem', fontWeight: 700,
                          }} title={row.warning}>!</span>
                        )}
                      </td>
                      {['bull', 'bear', 'sideways', 'high_vol'].map(regime => (
                        <React.Fragment key={regime}>
                          <td style={{ ...tdStyle, textAlign: 'right', color: pctColor(row[regime]?.price_return) }}>
                            {fmtPct(row[regime]?.price_return)}
                          </td>
                          <td style={{ ...tdStyle, textAlign: 'right', color: pctColor(row[regime]?.income_return) }}>
                            {fmtPct(row[regime]?.income_return)}
                          </td>
                          <td style={{ ...tdStyle, textAlign: 'right', color: pctColor(row[regime]?.total_return), fontWeight: 600 }}>
                            {fmtPct(row[regime]?.total_return)}
                          </td>
                          <td style={{ ...tdStyle, textAlign: 'right', color: pctColor(row[regime]?.max_dd) }}>
                            {fmtPct(row[regime]?.max_dd)}
                          </td>
                        </React.Fragment>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* Grouped bar chart */}
          {result.bar_chart && (
            <div className="card" style={{ padding: '0.75rem 1rem' }}>
              <p style={{ color: 'var(--text-dim)', fontSize: '0.8rem', margin: '0 0 0.3rem' }}>
                Visual comparison of total return (price + income) by ticker across market conditions.
                Taller bars = stronger performance in that regime.
              </p>
              <div ref={regimeBarRef} id="regime-bar" />
            </div>
          )}
        </>
      )}
    </>
  )
}

// ─── Shared styles ─────────────────────────────────────────────────────────────

const thStyle = {
  padding: '0.4rem 0.6rem',
  color: 'var(--text-dim)',
  fontWeight: 600,
  textAlign: 'left',
  whiteSpace: 'nowrap',
}

const tdStyle = {
  padding: '0.4rem 0.6rem',
  color: 'var(--text)',
}

const tableStyle = {
  width: '100%', maxWidth: OVERLAP_MAX_WIDTH, minWidth: '40rem',
  tableLayout: 'fixed', borderCollapse: 'collapse', fontSize: '0.85rem',
}

const ellipsis = { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }

const linkButtonStyle = {
  background: 'none', border: 'none', padding: 0, cursor: 'pointer', font: 'inherit',
  color: 'var(--accent-2)', textDecoration: 'underline dotted', textAlign: 'left',
  maxWidth: '100%', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
}

const selectStyle = {
  padding: '0.35rem 0.6rem',
  background: 'var(--bg)',
  border: '1px solid var(--p-3a3a5c)',
  borderRadius: 4,
  color: 'var(--text)',
  fontSize: '0.85rem',
  minWidth: 120,
}

// ─── Main Component ────────────────────────────────────────────────────────────

export default function ConsolidationAnalysis() {
  const { isDark } = useTheme()
  const pf = useProfileFetch()
  const { selection } = useProfile()
  const location = useLocation()
  const [activeTab, setActiveTab] = useState('overlap')
  const [holdings, setHoldings] = useState([])
  const [preselectedSell, setPreselectedSell] = useState('')
  const [preselectedBuy, setPreselectedBuy] = useState('')

  // Read URL params for deep-linking (e.g. from Macro Dashboard)
  useEffect(() => {
    const params = new URLSearchParams(location.search)
    const tab = params.get('tab')
    const sell = params.get('sell')
    const buy = params.get('buy')
    if (tab === 'simulator') {
      setActiveTab('simulator')
      if (sell) setPreselectedSell(sell.toUpperCase())
      setPreselectedBuy(buy ? buy.toUpperCase() : '')
    }
  }, [location.search])

  // Fetch holdings for dropdowns
  useEffect(() => {
    pf('/api/holdings')
      .then(r => r.json())
      .then(data => {
        if (Array.isArray(data)) setHoldings(data)
        else if (data.holdings) setHoldings(data.holdings)
      })
      .catch(() => {})
  }, [pf, selection])

  // Quick-simulate from Overlap tab: switch to simulator with the sell/buy pair
  const handleSimulate = useCallback((sell, buy) => {
    setPreselectedSell(sell)
    setPreselectedBuy(buy || '')
    setActiveTab('simulator')
  }, [])

  return (
    <div className="page">
      <h1 style={{ marginBottom: '0.3rem' }}>Consolidation Analysis</h1>
      <p style={{ color: 'var(--text-dim)', fontSize: '0.85rem', marginBottom: '1rem' }}>
        Identify overlapping holdings, simulate consolidation trades, and analyze performance across market regimes.
      </p>

      {/* Tabs */}
      <div className="tabs">
        <button className={`tab ${activeTab === 'overlap' ? 'active' : ''}`}
          onClick={() => setActiveTab('overlap')}>
          Overlap Map
        </button>
        <button className={`tab ${activeTab === 'simulator' ? 'active' : ''}`}
          onClick={() => setActiveTab('simulator')}>
          Consolidation Simulator
        </button>
        <button className={`tab ${activeTab === 'regimes' ? 'active' : ''}`}
          onClick={() => setActiveTab('regimes')}>
          Market Regime Analysis
        </button>
      </div>

      {/* Kept mounted so its results survive a trip to the simulator; keyed
          on the portfolio so switching portfolios starts it over. */}
      <div style={{ display: activeTab === 'overlap' ? undefined : 'none' }}>
        <OverlapTab key={selection} pf={pf} onSimulate={handleSimulate} />
      </div>
      {activeTab === 'simulator' && (
        <SimulatorTab pf={pf} holdings={holdings}
          preselectedSell={preselectedSell} preselectedBuy={preselectedBuy} />
      )}
      {activeTab === 'regimes' && (
        <RegimeTab pf={pf} holdings={holdings} />
      )}
    </div>
  )
}

