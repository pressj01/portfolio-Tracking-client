import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react'
import Plot from '../components/ThemedPlot'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { NavLink, useNavigate, useSearchParams } from 'react-router-dom'
import { formatMoney } from '../utils/money'
import { fitReading } from '../utils/readingLabels'
import NotFinancialAdviceNotice from '../components/NotFinancialAdviceNotice'
import { robustScale, sideStrength, signalVerdict } from '../utils/regimeSignal'
import RiskConsensusTab from './RiskConsensusTab'
import MacroPulseTab from './MacroPulseTab'
import TrendOverlayTab from './TrendOverlayTab'
import OrcaTab from './OrcaTab'
import VixTab from './VixTab'
import BreadthTab from './BreadthTab'
import OptionsPositioningTab from './OptionsPositioningTab'
import LiquidityTab from './LiquidityTab'
import FearGreedTab from './FearGreedTab'
import FundamentalsTab from './FundamentalsTab'
import { DataHealthButton } from '../components/DataHealth'
import MacroVerdictStrip from '../components/MacroVerdictStrip'
import FullChartModal, { ChartLink } from '../components/FullChartModal'

// ─── Helpers ──────────────────────────────────────────────────────────────────

function fmt$(v) {
  if (v == null) return '--'
  return formatMoney(v, { fallback: '--' })
}
function fmtPct(v) {
  if (v == null) return '--'
  return Number(v).toFixed(1) + '%'
}
function fmtNum(v, dec = 2) {
  if (v == null) return '--'
  return Number(v).toFixed(dec)
}

function directionArrow(d) {
  if (d === 'rising') return { symbol: '^', color: '#4caf50' }
  if (d === 'falling') return { symbol: 'v', color: '#ef5350' }
  return { symbol: '->', color: '#90a4ae' }
}

function scoreBadgeColor(score) {
  if (score == null) return '#555'
  if (score > 0.3) return '#2e7d32'
  if (score > -0.3) return '#f9a825'
  return '#c62828'
}

function labelColor(label) {
  if (!label) return '#aaa'
  if (label === 'Favorable' || label === 'Well Positioned') return '#4caf50'
  if (label === 'Unfavorable' || label === 'Poorly Positioned') return '#ef5350'
  if (label.includes('Slightly Favorable')) return '#81c784'
  if (label.includes('Slightly Unfavorable')) return '#ef9a9a'
  return '#90a4ae'
}

// ─── Tab 1: Macro Conditions ──────────────────────────────────────────────────

function ConditionsTab({ pf }) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [data, setData] = useState(null)

  const load = useCallback(() => {
    setLoading(true)
    setError(null)
    pf('/api/macro/conditions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({}),
    })
      .then(r => r.json())
      .then(d => { if (d.error) setError(d.error); else setData(d) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [pf])

  useEffect(() => { load() }, [load])

  if (loading) return <p style={{ color: 'var(--accent-2)' }}>Loading macro conditions...</p>
  if (error) return <p style={{ color: 'var(--neg-2)' }}>{error}</p>
  if (!data) return null

  const indicators = data.indicators || {}
  const history = data.indicator_history || {}
  const dates = history.dates || []

  const indicatorKeys = ['inflation_proxy', 'oil', 'rates_10y', 'rates_short', 'usd', 'gold', 'vix', 'spy']
  const historyKeys = {
    inflation_proxy: 'inflation_proxy', oil: 'oil', rates_10y: 'rates_10y',
    rates_short: 'rates_short', usd: 'usd', gold: 'gold', vix: 'vix', spy: 'spy',
  }

  return (
    <div>
      {/* Regime badge */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem', alignItems: 'center', marginBottom: '1rem' }}>
        <div style={{
          background: 'linear-gradient(135deg, var(--p-1a237e), var(--p-283593))',
          border: '1px solid var(--p-3949ab)',
          borderRadius: 8, padding: '0.75rem 1.25rem',
        }}>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-dim-2)', marginBottom: 4 }}>Current Regime</div>
          <div style={{ fontSize: '1.2rem', fontWeight: 700, color: 'var(--p-e0e8f0)' }}>{data.current_regime}</div>
        </div>
        {data.overlays?.length > 0 && data.overlays.map((o, i) => (
          <div key={i} style={{
            background: o.includes('High Volatility') ? 'var(--p-4a1010)' : 'var(--p-1a3a1a)',
            border: `1px solid ${o.includes('High Volatility') || o.includes('Rising') ? 'var(--danger-solid)' : 'var(--success-solid)'}`,
            borderRadius: 8, padding: '0.5rem 1rem', fontSize: '0.9rem', fontWeight: 600,
            color: o.includes('High Volatility') || o.includes('Rising Vol') ? 'var(--neg-2)' : 'var(--p-4caf50)',
          }}>{o}</div>
        ))}
      </div>
      <p style={{ color: 'var(--text-dim)', fontSize: '0.85rem', marginBottom: '1.25rem' }}>{data.regime_description}</p>

      {/* Indicator cards */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))', gap: '0.75rem' }}>
        {indicatorKeys.map(key => {
          const ind = indicators[key]
          if (!ind) return null
          const arrow = directionArrow(ind.direction)
          const histData = history[historyKeys[key]] || []

          return (
            <div key={key} style={{
              background: 'var(--p-1e293b)', border: '1px solid var(--p-334155)', borderRadius: 8,
              padding: '0.75rem', display: 'flex', flexDirection: 'column', gap: 6,
            }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontWeight: 600, color: 'var(--p-e0e8f0)', fontSize: '0.9rem' }}>{ind.label}</span>
                <span style={{ color: arrow.color, fontWeight: 700, fontSize: '0.85rem' }}>
                  {arrow.symbol} {ind.direction}
                </span>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
                <span style={{ fontSize: '1.3rem', fontWeight: 700, color: 'var(--white)' }}>
                  {key === 'oil' || key === 'gold' ? fmt$(ind.value) : fmtNum(ind.value)}
                </span>
                <span style={{
                  fontSize: '0.8rem', fontWeight: 600,
                  color: ind.change_3m > 0 ? 'var(--p-4caf50)' : ind.change_3m < 0 ? 'var(--neg-2)' : 'var(--text-dim-2)',
                }}>
                  {ind.change_3m != null ? ((ind.change_3m > 0 ? '+' : '') + fmtNum(ind.change_3m) +
                    (key === 'rates_10y' || key === 'rates_short' || key === 'vix' ? ' pts' : '%')) : '--'}
                  <span style={{ color: 'var(--text-faint)', marginLeft: 4 }}>3mo</span>
                </span>
              </div>
              {/* Sparkline */}
              {dates.length > 0 && histData.length > 0 && (
                <Plot
                  data={[{
                    x: dates, y: histData, type: 'scatter', mode: 'lines',
                    line: { color: arrow.color, width: 1.5 },
                    hoverinfo: 'x+y',
                  }]}
                  layout={{
                    height: 60, margin: { t: 2, b: 2, l: 2, r: 2 },
                    paper_bgcolor: 'transparent', plot_bgcolor: 'transparent',
                    xaxis: { visible: false }, yaxis: { visible: false },
                  }}
                  config={{ displayModeBar: false, staticPlot: true }}
                  style={{ width: '100%', height: 60 }}
                />
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

// ─── Tab 2: Portfolio Exposure ────────────────────────────────────────────────

function ExposureTab({ pf }) {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [data, setData] = useState(null)
  const [hoveredRow, setHoveredRow] = useState(-1)
  const [chartTicker, setChartTicker] = useState(null)

  const load = useCallback(() => {
    setLoading(true)
    setError(null)
    pf('/api/macro/exposure', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({}),
    })
      .then(r => r.json())
      .then(d => { if (d.error) setError(d.error); else setData(d) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [pf])

  useEffect(() => { load() }, [load])

  if (loading) return <p style={{ color: 'var(--accent-2)' }}>Analyzing portfolio exposure...</p>
  if (error) return <p style={{ color: 'var(--neg-2)' }}>{error}</p>
  if (!data) return null

  const by_sens = data.by_sensitivity || {}
  const holdings = data.holdings_detail || []

  // Build bar chart data for sensitivity breakdown
  const sensKeys = Object.keys(by_sens).filter(k => k !== 'unclassified').sort((a, b) => (by_sens[b].pct || 0) - (by_sens[a].pct || 0))
  const barColors = {
    inflation_benefiting: '#4caf50', inflation_negative: '#ef5350', inflation_neutral: '#90a4ae',
    rate_sensitive_positive: '#66bb6a', rate_sensitive_negative: '#e57373', rate_sensitive_mild: '#ffb74d',
    commodity_linked: '#ffca28', safe_haven: '#42a5f5', growth_equity: '#ab47bc', unclassified: '#555',
  }

  return (
    <div>
      {/* Regime + Alignment header */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '1rem', marginBottom: '1rem', alignItems: 'center' }}>
        <div style={{
          background: 'var(--p-1e293b)', border: '1px solid var(--p-334155)', borderRadius: 8,
          padding: '0.75rem 1.25rem', textAlign: 'center',
        }}>
          <div style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)', marginBottom: 4 }}>Current Regime</div>
          <div style={{ fontSize: '1rem', fontWeight: 700, color: 'var(--p-e0e8f0)' }}>{data.current_regime}</div>
        </div>

        <div style={{
          background: 'var(--p-1e293b)', border: '1px solid var(--p-334155)', borderRadius: 8,
          padding: '0.75rem 1.25rem', textAlign: 'center', minWidth: 180,
        }}>
          <div style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)', marginBottom: 4 }}>Portfolio Alignment</div>
          <div style={{ fontSize: '1.4rem', fontWeight: 700, color: labelColor(data.alignment_label) }}>
            {fmtNum(data.portfolio_alignment_score)}
          </div>
          <div style={{ fontSize: '0.8rem', fontWeight: 600, color: labelColor(data.alignment_label) }}>
            {data.alignment_label}
          </div>
        </div>

        <div style={{
          background: 'var(--p-1e293b)', border: '1px solid var(--p-334155)', borderRadius: 8,
          padding: '0.75rem 1.25rem', textAlign: 'center',
        }}>
          <div style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)', marginBottom: 4 }}>Total Value</div>
          <div style={{ fontSize: '1.2rem', fontWeight: 700, color: 'var(--p-e0e8f0)' }}>{fmt$(data.total_value)}</div>
        </div>
      </div>

      {/* Unclassified warning */}
      {data.unclassified_warning && (
        <div style={{
          background: 'var(--p-4a3510)', border: '1px solid var(--warning)', borderRadius: 6,
          padding: '0.6rem 1rem', marginBottom: '1rem', color: 'var(--p-ffca28)', fontSize: '0.85rem',
        }}>
          Warning: {data.unclassified_warning}
        </div>
      )}

      {/* Alignment gauge */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '1rem', marginBottom: '1rem' }}>
        <div style={{ flex: '1 1 350px', minWidth: 300 }}>
          <Plot
            data={[{
              type: 'indicator', mode: 'gauge+number',
              value: data.portfolio_alignment_score,
              gauge: {
                axis: { range: [-1, 1], tickcolor: '#aaa', dtick: 0.5 },
                bar: { color: labelColor(data.alignment_label) },
                bgcolor: '#1e293b',
                bordercolor: '#334155',
                steps: [
                  { range: [-1, -0.3], color: 'rgba(239,83,80,0.15)' },
                  { range: [-0.3, 0.3], color: 'rgba(144,164,174,0.1)' },
                  { range: [0.3, 1], color: 'rgba(76,175,80,0.15)' },
                ],
              },
              number: { font: { color: '#e0e8f0', size: 28 }, valueformat: '.2f' },
            }]}
            layout={{
              height: 200, margin: { t: 30, b: 0, l: 30, r: 30 },
              paper_bgcolor: 'transparent', plot_bgcolor: 'transparent',
              font: { color: '#aaa' },
            }}
            config={{ displayModeBar: false }}
            style={{ width: '100%', height: 200 }}
          />
        </div>

        {/* Sensitivity breakdown bar */}
        <div style={{ flex: '1 1 400px', minWidth: 300 }}>
          <Plot
            data={[{
              type: 'bar', orientation: 'h',
              y: sensKeys.map(k => by_sens[k].label || k),
              x: sensKeys.map(k => by_sens[k].pct || 0),
              marker: { color: sensKeys.map(k => barColors[k] || '#555') },
              text: sensKeys.map(k => fmtPct(by_sens[k].pct)),
              textposition: 'outside',
              textfont: { color: '#ccc', size: 11 },
              hovertemplate: '%{y}: %{x:.1f}%<br>%{customdata}<extra></extra>',
              customdata: sensKeys.map(k => fmt$(by_sens[k].value)),
            }]}
            layout={{
              height: 280, margin: { t: 10, b: 30, l: 170, r: 60 },
              paper_bgcolor: 'transparent', plot_bgcolor: 'transparent',
              xaxis: { title: '% of Portfolio', color: '#aaa', gridcolor: '#334155' },
              yaxis: { color: '#ccc', automargin: true },
              font: { color: '#aaa' },
            }}
            config={{ displayModeBar: false }}
            style={{ width: '100%', height: 280 }}
          />
        </div>
      </div>

      {/* Holdings table */}
      <h3 style={{ color: 'var(--p-e0e8f0)', marginBottom: '0.5rem' }}>Holdings Detail</h3>
      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.82rem' }}>
          <thead>
            <tr style={{ borderBottom: '2px solid var(--p-334155)' }}>
              <th style={thStyle}>Ticker</th>
              <th style={thStyle}>Description</th>
              <th style={thStyle}>Pillar</th>
              <th style={{ ...thStyle, textAlign: 'right' }}>Value</th>
              <th style={{ ...thStyle, textAlign: 'right' }}>% Port</th>
              <th style={thStyle}>Sensitivity</th>
              <th style={thStyle}>Source</th>
              <th style={{ ...thStyle, textAlign: 'center' }}>Score</th>
              <th style={{ ...thStyle, textAlign: 'center' }}>Label</th>
              <th style={{ ...thStyle, textAlign: 'center' }}>Action</th>
            </tr>
          </thead>
          <tbody>
            {holdings.map((h, i) => (
              <tr key={i}
                onMouseEnter={() => setHoveredRow(i)}
                onMouseLeave={() => setHoveredRow(-1)}
                style={{
                  borderBottom: '1px solid var(--p-1e293b)',
                  background: hoveredRow === i
                    ? 'rgba(144,202,249,0.12)'
                    : h.macro_label === 'Unfavorable' ? 'rgba(239,83,80,0.06)'
                    : h.macro_label === 'Favorable' ? 'rgba(76,175,80,0.06)' : 'transparent',
                  cursor: 'default',
                  transition: 'background 0.15s ease',
              }}>
                <td style={{ ...tdStyle, fontWeight: 600 }}><ChartLink ticker={h.ticker} onOpen={setChartTicker} /></td>
                <td style={{ ...tdStyle, maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {h.description}
                </td>
                <td style={tdStyle}>{h.pillar_name}</td>
                <td style={{ ...tdStyle, textAlign: 'right' }}>{fmt$(h.current_value)}</td>
                <td style={{ ...tdStyle, textAlign: 'right' }}>{fmtPct(h.pct_of_portfolio)}</td>
                <td style={tdStyle}>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 3 }}>
                    {h.sensitivity_tags?.map((tag, ti) => (
                      <span key={ti} style={{
                        background: barColors[tag] || 'var(--p-555)', color: 'var(--black)',
                        borderRadius: 4, padding: '1px 6px', fontSize: '0.7rem', fontWeight: 600,
                      }}>{tag.replace(/_/g, ' ')}</span>
                    ))}
                  </div>
                </td>
                <td style={{ ...tdStyle, color: 'var(--text-dim-2)', fontSize: '0.75rem' }}>{h.sensitivity_source}</td>
                <td style={{ ...tdStyle, textAlign: 'center' }}>
                  <span style={{
                    background: scoreBadgeColor(h.macro_score), color: 'var(--white)',
                    borderRadius: 4, padding: '2px 8px', fontWeight: 700, fontSize: '0.8rem',
                  }}>{fmtNum(h.macro_score)}</span>
                </td>
                <td style={{ ...tdStyle, textAlign: 'center', fontWeight: 600, color: labelColor(h.macro_label) }}>
                  {h.macro_label}
                </td>
                <td style={{ ...tdStyle, textAlign: 'center' }}>
                  {h.macro_label === 'Unfavorable' && (
                    <button
                      style={{
                        background: 'var(--p-1a237e)', color: 'var(--accent-2)', border: '1px solid var(--p-3949ab)',
                        borderRadius: 4, padding: '3px 8px', cursor: 'pointer', fontSize: '0.72rem',
                      }}
                      onClick={() => navigate(`/consolidation?tab=simulator&sell=${h.ticker}`)}
                      title="Simulate consolidation for this ticker"
                    >Consolidate</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {chartTicker && <FullChartModal ticker={chartTicker} onClose={() => setChartTicker(null)} />}
    </div>
  )
}

// ─── Tab 3: Rebalancing Tilts ─────────────────────────────────────────────────

function TiltsTab({ pf }) {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [data, setData] = useState(null)

  const load = useCallback(() => {
    setLoading(true)
    setError(null)
    pf('/api/macro/rebalance-suggestions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({}),
    })
      .then(r => r.json())
      .then(d => { if (d.error) setError(d.error); else setData(d) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [pf])

  useEffect(() => { load() }, [load])

  if (loading) return <p style={{ color: 'var(--accent-2)' }}>Generating rebalancing suggestions...</p>
  if (error) return <p style={{ color: 'var(--neg-2)' }}>{error}</p>
  if (!data) return null

  const suggestions = data.suggestions || []
  const nextDollar = data.next_dollar_allocation || {}
  const pieLabels = Object.keys(nextDollar)
  const pieValues = Object.values(nextDollar)
  const pieColors = ['#4caf50', '#66bb6a', '#81c784', '#a5d6a7', '#c8e6c9', '#ffca28', '#42a5f5', '#ab47bc']

  return (
    <div>
      <div style={{
        background: 'rgba(255, 202, 40, 0.08)', border: '1px solid var(--warning)', borderRadius: 8,
        color: 'var(--text-muted)', fontSize: '0.8rem', lineHeight: 1.45, padding: '0.65rem 0.85rem', marginBottom: '1rem',
      }}>
        Educational model output only. These rule-based allocation comparisons are not personalized investment advice or directions to buy, sell, increase, or reduce a holding. Review your own goals, risks, taxes, and constraints before making any decision.
      </div>
      {/* Header */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '1rem', marginBottom: '1rem', alignItems: 'center' }}>
        <div style={{
          background: 'var(--p-1e293b)', border: '1px solid var(--p-334155)', borderRadius: 8,
          padding: '0.75rem 1.25rem',
        }}>
          <div style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)', marginBottom: 4 }}>Current Regime</div>
          <div style={{ fontSize: '1rem', fontWeight: 700, color: 'var(--p-e0e8f0)' }}>{data.current_regime}</div>
        </div>
        {data.conditions && (
          <div style={{
            background: 'var(--p-1e293b)', border: '1px solid var(--p-334155)', borderRadius: 8,
            padding: '0.75rem 1.25rem',
          }}>
            <div style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)', marginBottom: 4 }}>Active Conditions</div>
            <div style={{ fontSize: '1rem', fontWeight: 700, color: 'var(--p-ffca28)' }}>{data.conditions}</div>
          </div>
        )}
        <div style={{
          background: 'var(--p-1e293b)', border: '1px solid var(--p-334155)', borderRadius: 8,
          padding: '0.75rem 1.25rem',
        }}>
          <div style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)', marginBottom: 4 }}>Alignment Score</div>
          <div style={{ fontSize: '1.2rem', fontWeight: 700, color: labelColor(data.alignment_score > 0.3 ? 'Favorable' : data.alignment_score < -0.3 ? 'Unfavorable' : 'Neutral') }}>
            {fmtNum(data.alignment_score)}
          </div>
        </div>
      </div>

      {/* Breakeven Rebalancing Target */}
      {data.breakeven_target?.tags?.length > 0 && (
        <div style={{
          background: 'var(--p-1e293b)', border: '1px solid var(--p-334155)', borderRadius: 8,
          padding: '1rem 1.25rem', marginBottom: '1rem',
        }}>
          <h3 style={{ color: 'var(--p-e0e8f0)', margin: '0 0 0.5rem' }}>
            Illustrative Neutral-Alignment Scenario
            <span style={{ fontSize: '0.75rem', color: 'var(--text-dim-2)', fontWeight: 400, marginLeft: 8 }}>
              Model comparison: {fmtPct(data.breakeven_target.total_shift_pct)} ({fmt$(data.breakeven_target.total_shift_needed)}) from unfavorable {'->'} favorable to reach neutral alignment
            </span>
          </h3>
          <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '0.75rem', flexWrap: 'wrap' }}>
            <div style={{ background: 'rgba(239,83,80,0.1)', border: '1px solid var(--danger-solid)', borderRadius: 6, padding: '0.4rem 0.75rem', textAlign: 'center' }}>
              <div style={{ fontSize: '0.65rem', color: 'var(--p-ef9a9a)' }}>Unfavorable</div>
              <div style={{ fontSize: '1rem', fontWeight: 700, color: 'var(--neg-2)' }}>{fmtPct(data.breakeven_target.current_unfavorable_pct)}</div>
            </div>
            <div style={{ background: 'rgba(255,202,40,0.08)', border: '1px solid var(--warning)', borderRadius: 6, padding: '0.4rem 0.75rem', textAlign: 'center' }}>
              <div style={{ fontSize: '0.65rem', color: 'var(--p-fff59d)' }}>Neutral</div>
              <div style={{ fontSize: '1rem', fontWeight: 700, color: 'var(--p-ffca28)' }}>{fmtPct(data.breakeven_target.current_neutral_pct)}</div>
            </div>
            <div style={{ background: 'rgba(76,175,80,0.08)', border: '1px solid var(--success-solid)', borderRadius: 6, padding: '0.4rem 0.75rem', textAlign: 'center' }}>
              <div style={{ fontSize: '0.65rem', color: 'var(--p-a5d6a7)' }}>Favorable</div>
              <div style={{ fontSize: '1rem', fontWeight: 700, color: 'var(--p-4caf50)' }}>{fmtPct(data.breakeven_target.current_favorable_pct)}</div>
            </div>
          </div>
          <table style={{ width: '100%', borderCollapse: 'collapse' }}>
            <thead>
              <tr style={{ borderBottom: '1px solid var(--p-334155)' }}>
                <th style={{ ...thStyle, width: '30%' }}>Asset Class</th>
                <th style={{ ...thStyle, textAlign: 'right' }}>Current %</th>
                <th style={{ ...thStyle, textAlign: 'right' }}>Target %</th>
                <th style={{ ...thStyle, textAlign: 'right' }}>Underweight</th>
                <th style={{ ...thStyle, textAlign: 'right' }}>To Add</th>
              </tr>
            </thead>
            <tbody>
              {data.breakeven_target.tags.map((t, i) => (
                <tr key={i} style={{ borderBottom: '1px solid var(--grid-line)' }}>
                  <td style={{ ...tdStyle, fontWeight: 600, color: 'var(--p-81c784)' }}>{t.label}</td>
                  <td style={{ ...tdStyle, textAlign: 'right' }}>{fmtPct(t.current_pct)}</td>
                  <td style={{ ...tdStyle, textAlign: 'right', color: 'var(--p-4caf50)' }}>{fmtPct(t.target_pct)}</td>
                  <td style={{ ...tdStyle, textAlign: 'right', color: 'var(--p-ffca28)', fontWeight: 600 }}>+{fmtPct(t.gap_pct)}</td>
                  <td style={{ ...tdStyle, textAlign: 'right', color: 'var(--p-4caf50)' }}>{fmt$(t.gap_dollars)}</td>
                </tr>
              ))}
              <tr style={{ borderTop: '2px solid var(--p-334155)' }}>
                <td style={{ ...tdStyle, fontWeight: 700, color: 'var(--p-e0e8f0)' }}>Total Shift</td>
                <td style={tdStyle}></td>
                <td style={tdStyle}></td>
                <td style={{ ...tdStyle, textAlign: 'right', color: 'var(--p-ffca28)', fontWeight: 700 }}>+{fmtPct(data.breakeven_target.total_shift_pct)}</td>
                <td style={{ ...tdStyle, textAlign: 'right', color: 'var(--p-4caf50)', fontWeight: 700 }}>{fmt$(data.breakeven_target.total_shift_needed)}</td>
              </tr>
            </tbody>
          </table>
        </div>
      )}

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '1.5rem' }}>
        {/* Next dollar pie chart */}
        {pieLabels.length > 0 && (
          <div style={{ flex: '0 1 380px' }}>
            <h3 style={{ color: 'var(--p-e0e8f0)', marginBottom: '0.5rem' }}>Illustrative Next-Dollar Allocation</h3>
            <Plot
              data={[{
                type: 'pie',
                labels: pieLabels,
                values: pieValues,
                marker: { colors: pieColors.slice(0, pieLabels.length) },
                textinfo: 'label+percent',
                textfont: { color: '#fff', size: 11 },
                hovertemplate: '%{label}: %{value}%<extra></extra>',
                hole: 0.4,
              }]}
              layout={{
                height: 320, margin: { t: 10, b: 10, l: 10, r: 10 },
                paper_bgcolor: 'transparent', plot_bgcolor: 'transparent',
                legend: { font: { color: '#ccc', size: 11 }, orientation: 'h', y: -0.1 },
                showlegend: true,
              }}
              config={{ displayModeBar: false }}
              style={{ width: '100%', height: 320 }}
            />
          </div>
        )}

        {/* Suggestion cards */}
        <div style={{ flex: '1 1 400px' }}>
          <h3 style={{ color: 'var(--p-e0e8f0)', marginBottom: '0.5rem' }}>Model Tilt Comparisons</h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
            {suggestions.map((s, i) => {
              const isIncrease = s.action === 'increase'
              const isReduce = s.action === 'reduce'
              const isHold = s.action === 'hold'
              const borderColor = isIncrease ? '#2e7d32' : isReduce ? '#c62828' : '#546e7a'
              const bgColor = isIncrease ? 'rgba(76,175,80,0.08)' : isReduce ? 'rgba(239,83,80,0.08)' : 'rgba(84,110,122,0.08)'
              const actionLabel = isIncrease ? 'MODEL INCREASE' : isReduce ? 'MODEL REDUCE' : 'MODEL HOLD'
              const actionColor = isIncrease ? '#4caf50' : isReduce ? '#ef5350' : '#90a4ae'

              return (
                <div key={i} style={{
                  background: bgColor, border: `1px solid ${borderColor}`,
                  borderRadius: 8, padding: '0.75rem 1rem',
                }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                    <span style={{ fontWeight: 700, fontSize: '0.95rem', color: actionColor }}>
                      {actionLabel}: {s.target_label || 'Current Allocation'}
                    </span>
                    {s.current_pct != null && (
                      <span style={{ fontSize: '0.8rem', color: 'var(--text-dim-2)' }}>
                        {fmtPct(s.current_pct)} {'->'} {fmtPct(s.suggested_pct)}
                      </span>
                    )}
                  </div>
                  <p style={{ color: 'var(--text-muted)', fontSize: '0.82rem', margin: '4px 0 8px' }}>{s.reason}</p>

                  {/* Tickers */}
                  {(s.tickers_in_portfolio?.length > 0 || s.tickers_to_consider_reducing?.length > 0) && (
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4, marginBottom: 6 }}>
                      {(s.tickers_in_portfolio || s.tickers_to_consider_reducing || []).map((t, ti) => (
                        <span key={ti} style={{
                          background: 'var(--p-263238)', border: '1px solid var(--secondary-solid)',
                          borderRadius: 4, padding: '2px 8px', fontSize: '0.75rem',
                          color: 'var(--accent-2)', fontWeight: 600,
                        }}>{t}</span>
                      ))}
                    </div>
                  )}

                  {/* Candidate ETFs for categories user lacks exposure */}
                  {isIncrease && s.candidate_etfs?.length > 0 && (
                    <div style={{ marginTop: 6, marginBottom: 6 }}>
                      <div style={{ fontSize: '0.75rem', color: 'var(--text-dim-2)', marginBottom: 4, fontWeight: 600 }}>
                        Consider adding:
                      </div>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                        {s.candidate_etfs.map((c, ci) => (
                          <span key={ci} style={{
                            background: 'var(--p-1a3a1a)', border: '1px solid var(--success-solid)',
                            borderRadius: 4, padding: '2px 8px', fontSize: '0.75rem',
                            color: 'var(--p-81c784)', fontWeight: 600,
                          }} title={c.name}>{c.ticker}</span>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Consolidation link */}
                  {isReduce && s.consolidation_link && s.tickers_to_consider_reducing?.length > 0 && (
                    <button
                      style={{
                        background: 'var(--p-1a237e)', color: 'var(--accent-2)', border: '1px solid var(--p-3949ab)',
                        borderRadius: 4, padding: '4px 12px', cursor: 'pointer', fontSize: '0.78rem',
                        marginTop: 4,
                      }}
                      onClick={() => navigate(`/consolidation?tab=simulator&sell=${s.tickers_to_consider_reducing[0]}`)}
                    >
                      View in Consolidation Simulator {'->'}
                    </button>
                  )}
                </div>
              )
            })}
          </div>
        </div>
      </div>
    </div>
  )
}

// ─── Income Benchmark Tab ────────────────────────────────────────────────────

function IncomeBenchmarkTab({ pf }) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [data, setData] = useState(null)
  const [expandedBucket, setExpandedBucket] = useState(null)
  const [bucketOpts, setBucketOpts] = useState([])
  const [saving, setSaving] = useState({})
  const [ibSort, setIbSort] = useState({ col: null, asc: true })
  const expandedRowRef = useRef(null)

  // Target editing state
  const [editingTargets, setEditingTargets] = useState(false)
  const [draftTargets, setDraftTargets] = useState({})
  const [defaults, setDefaults] = useState({})
  const [isCustom, setIsCustom] = useState(false)
  const [targetSaving, setTargetSaving] = useState(false)

  // Auto-scroll to expanded bucket after sort changes
  useEffect(() => {
    if (expandedBucket && expandedRowRef.current) {
      expandedRowRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    }
  }, [ibSort, expandedBucket])

  const load = useCallback(() => {
    setLoading(true)
    setError(null)
    Promise.all([
      pf('/api/macro/income-benchmark', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({}),
      }).then(r => r.json()),
      pf('/api/income/overrides').then(r => r.json()),
      pf('/api/income/targets').then(r => r.json()),
    ])
      .then(([d, ovr, tgt]) => {
        if (d.error) { setError(d.error); return }
        setData(d)
        setBucketOpts(ovr.bucket_options || [])
        if (tgt.targets) {
          setDraftTargets(tgt.targets)
          setDefaults(tgt.defaults || {})
          setIsCustom(tgt.is_custom || false)
        }
      })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [pf])

  useEffect(() => { load() }, [load])

  const handleBucketChange = useCallback((ticker, newBucket) => {
    setSaving(s => ({ ...s, [ticker]: true }))
    const isRevert = newBucket === '__revert__'
    const endpoint = '/api/income/overrides'
    const opts = isRevert
      ? { method: 'DELETE', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ticker }) }
      : { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ticker, bucket: newBucket }) }

    pf(endpoint, opts)
      .then(r => r.json())
      .then(d => {
        if (d.ok) {
          // Refresh data
          pf('/api/macro/income-benchmark', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({}),
          }).then(r => r.json()).then(fresh => { if (!fresh.error) setData(fresh) })
        } else { alert(d.error || 'Save failed') }
      })
      .catch(e => alert(e.message))
      .finally(() => setSaving(s => ({ ...s, [ticker]: false })))
  }, [pf])

  const draftTotal = Object.values(draftTargets).reduce((s, v) => s + (parseFloat(v) || 0), 0)

  const handleSaveTargets = useCallback(() => {
    if (Math.abs(draftTotal - 100) > 0.5) { alert(`Targets must sum to 100% (currently ${draftTotal.toFixed(1)}%)`); return }
    setTargetSaving(true)
    pf('/api/income/targets', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ targets: draftTargets }),
    })
      .then(r => r.json())
      .then(d => {
        if (d.ok) { setEditingTargets(false); setIsCustom(true); load() }
        else alert(d.error || 'Save failed')
      })
      .catch(e => alert(e.message))
      .finally(() => setTargetSaving(false))
  }, [pf, draftTargets, draftTotal, load])

  const handleResetTargets = useCallback(() => {
    setTargetSaving(true)
    pf('/api/income/targets', { method: 'DELETE' })
      .then(r => r.json())
      .then(d => {
        if (d.ok) { setEditingTargets(false); setIsCustom(false); setDraftTargets(d.targets || defaults); load() }
        else alert(d.error || 'Reset failed')
      })
      .catch(e => alert(e.message))
      .finally(() => setTargetSaving(false))
  }, [pf, defaults, load])

  if (loading) return <p style={{ color: 'var(--accent-2)' }}>Analyzing portfolio against income benchmark...</p>
  if (error) return <p style={{ color: 'var(--neg-2)' }}>{error}</p>
  if (!data) return null

  const { comparison, holdings_detail, summary } = data
  const barColors = ['#42a5f5', '#66bb6a', '#ab47bc', '#ff7043', '#ffca28', '#26a69a', '#ec407a', '#78909c']

  return (
    <div>
      {/* Summary cards */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1rem' }}>
        {[
          { label: 'Portfolio Value', value: fmt$(summary.total_value) },
          { label: 'Annual Income', value: fmt$(summary.total_annual_income) },
          { label: 'Monthly Income', value: fmt$(summary.total_monthly_income) },
          { label: 'Blended Yield', value: fmtPct(summary.blended_yield) },
          { label: 'Diversification', value: summary.diversification_score + '/100' },
        ].map((c, i) => (
          <div key={i} style={{
            background: 'var(--p-1e293b)', border: '1px solid var(--p-334155)', borderRadius: 8,
            padding: '0.6rem 1rem', minWidth: 130,
          }}>
            <div style={{ fontSize: '0.65rem', color: 'var(--text-dim-2)', marginBottom: 3 }}>{c.label}</div>
            <div style={{ fontSize: '1.1rem', fontWeight: 700, color: 'var(--p-e0e8f0)' }}>{c.value}</div>
          </div>
        ))}
      </div>

      {/* Edit Targets */}
      {!editingTargets ? (
        <div style={{ marginBottom: '0.75rem', display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <button onClick={() => setEditingTargets(true)}
            style={{ background: 'var(--p-334155)', color: 'var(--accent-2)', border: '1px solid var(--p-475569)', borderRadius: 6,
              padding: '0.35rem 0.75rem', fontSize: '0.75rem', cursor: 'pointer' }}>
            Edit Targets
          </button>
          {isCustom && <span style={{ fontSize: '0.7rem', color: 'var(--p-ffca28)' }}>Custom targets active</span>}
        </div>
      ) : (
        <div style={{
          background: 'var(--p-1e293b)', border: '1px solid var(--p-334155)', borderRadius: 8,
          padding: '0.75rem 1rem', marginBottom: '0.75rem',
        }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
            <span style={{ fontWeight: 600, color: 'var(--p-e0e8f0)', fontSize: '0.85rem' }}>Target Allocations</span>
            <span style={{
              fontSize: '0.75rem', fontWeight: 600,
              color: Math.abs(draftTotal - 100) > 0.5 ? 'var(--neg-2)' : 'var(--p-4caf50)',
            }}>
              Total: {draftTotal.toFixed(1)}%
            </span>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))', gap: '0.4rem' }}>
            {Object.entries(draftTargets).map(([bucket, pct]) => (
              <div key={bucket} style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)', flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{bucket}</span>
                <input type="number" min="0" max="100" step="1" value={pct}
                  onChange={e => setDraftTargets(prev => ({ ...prev, [bucket]: parseFloat(e.target.value) || 0 }))}
                  style={{
                    width: 56, textAlign: 'right', background: 'var(--p-0f172a)', color: 'var(--text)',
                    border: '1px solid var(--p-475569)', borderRadius: 4, padding: '3px 6px', fontSize: '0.78rem',
                  }}
                />
                <span style={{ fontSize: '0.72rem', color: 'var(--p-667)' }}>%</span>
              </div>
            ))}
          </div>
          <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.6rem' }}>
            <button onClick={handleSaveTargets} disabled={targetSaving || Math.abs(draftTotal - 100) > 0.5}
              style={{
                background: 'var(--success-solid)', color: 'var(--white)', border: 'none', borderRadius: 6,
                padding: '0.35rem 0.75rem', fontSize: '0.75rem', cursor: 'pointer',
                opacity: (targetSaving || Math.abs(draftTotal - 100) > 0.5) ? 0.5 : 1,
              }}>
              {targetSaving ? 'Saving...' : 'Save'}
            </button>
            <button onClick={() => { setEditingTargets(false); load() }}
              style={{ background: 'var(--secondary-solid)', color: 'var(--p-ccc)', border: 'none', borderRadius: 6,
                padding: '0.35rem 0.75rem', fontSize: '0.75rem', cursor: 'pointer' }}>
              Cancel
            </button>
            {isCustom && (
              <button onClick={handleResetTargets} disabled={targetSaving}
                style={{ background: 'transparent', color: 'var(--neg-2)', border: '1px solid var(--neg-2)', borderRadius: 6,
                  padding: '0.35rem 0.75rem', fontSize: '0.75rem', cursor: 'pointer',
                  opacity: targetSaving ? 0.5 : 1 }}>
                Reset to Defaults
              </button>
            )}
          </div>
        </div>
      )}

      {/* Horizontal bar comparison chart */}
      <div style={{ marginBottom: '1rem' }}>
        <Plot
          data={[
            {
              type: 'bar',
              y: comparison.map(c => c.bucket),
              x: comparison.map(c => c.actual_pct),
              orientation: 'h',
              name: 'Actual %',
              marker: { color: '#42a5f5' },
              text: comparison.map(c => fmtPct(c.actual_pct)),
              textposition: 'auto',
              textfont: { color: '#fff', size: 11 },
              hovertemplate: '%{y}: %{x:.1f}%<extra>Actual</extra>',
            },
            {
              type: 'bar',
              y: comparison.map(c => c.bucket),
              x: comparison.map(c => c.target_pct),
              orientation: 'h',
              name: 'Target %',
              marker: { color: 'rgba(255,255,255,0.15)', line: { color: '#ffca28', width: 2 } },
              text: comparison.map(c => c.target_pct + '%'),
              textposition: 'auto',
              textfont: { color: '#ffca28', size: 11 },
              hovertemplate: '%{y}: %{x:.1f}%<extra>Target</extra>',
            },
          ]}
          layout={{
            height: 340, barmode: 'group',
            margin: { t: 10, b: 30, l: 200, r: 30 },
            paper_bgcolor: 'transparent', plot_bgcolor: 'transparent',
            font: { color: '#ccc' },
            xaxis: { title: '% of Portfolio', gridcolor: '#1a2233', ticksuffix: '%' },
            yaxis: { autorange: 'reversed', gridcolor: '#1a2233' },
            legend: { orientation: 'h', y: 1.1, x: 0.5, xanchor: 'center', font: { color: '#ccc' } },
          }}
          config={{ displayModeBar: false }}
          style={{ width: '100%', height: 340 }}
        />
      </div>

      {/* Comparison table */}
      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr style={{ borderBottom: '2px solid var(--p-334155)' }}>
              {[
                { key: 'bucket', label: 'Income Bucket', align: 'left', width: '20%' },
                { key: 'target_pct', label: 'Target %', align: 'right' },
                { key: 'actual_pct', label: 'Actual %', align: 'right' },
                { key: 'diff_pct', label: 'Over/Under', align: 'right' },
                { key: 'quantity', label: 'Shares', align: 'right' },
                { key: 'actual_value', label: 'Actual Value', align: 'right' },
                { key: 'monthly_income', label: 'Monthly Income', align: 'right' },
                { key: 'bucket_yield', label: 'Yield', align: 'right' },
                { key: 'gap_dollars', label: 'To Target', align: 'right' },
              ].map(col => (
                <th key={col.key}
                  onClick={() => setIbSort(prev => ({ col: col.key, asc: prev.col === col.key ? !prev.asc : col.key === 'bucket' }))}
                  style={{ ...ibTh, textAlign: col.align, width: col.width, cursor: 'pointer', userSelect: 'none' }}
                >
                  {col.label} {ibSort.col === col.key ? (ibSort.asc ? '^' : 'v') : ''}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[...comparison].sort((a, b) => {
              if (!ibSort.col) return 0
              const av = a[ibSort.col], bv = b[ibSort.col]
              if (typeof av === 'string') return ibSort.asc ? av.localeCompare(bv) : bv.localeCompare(av)
              return ibSort.asc ? (av || 0) - (bv || 0) : (bv || 0) - (av || 0)
            }).map((c, i) => {
              const diff = c.diff_pct || 0
              const diffColor = diff > 2 ? '#4caf50' : diff < -2 ? '#ef5350' : '#ffca28'
              const isExpanded = expandedBucket === c.bucket
              const bucketHoldings = holdings_detail?.filter(h => h.bucket === c.bucket) || []

              return (
                <React.Fragment key={i}>
                  <tr
                    ref={isExpanded ? expandedRowRef : null}
                    style={{ borderBottom: '1px solid var(--grid-line)', cursor: bucketHoldings.length > 0 ? 'pointer' : 'default' }}
                    onClick={() => bucketHoldings.length > 0 && setExpandedBucket(isExpanded ? null : c.bucket)}
                  >
                    <td style={{ ...ibTd, fontWeight: 600, color: barColors[i % barColors.length] }}>
                      {bucketHoldings.length > 0 && <span style={{ fontSize: '0.7rem', marginRight: 4 }}>{isExpanded ? 'v' : '>'}</span>}
                      {c.bucket}
                      <span style={{ color: 'var(--p-666)', fontSize: '0.7rem', marginLeft: 4 }}>({c.tickers?.length || 0})</span>
                    </td>
                    <td style={{ ...ibTd, textAlign: 'right' }}>{c.target_pct}%</td>
                    <td style={{ ...ibTd, textAlign: 'right' }}>{fmtPct(c.actual_pct)}</td>
                    <td style={{ ...ibTd, textAlign: 'right', color: diffColor, fontWeight: 600 }}>
                      {diff > 0 ? '+' : ''}{fmtPct(diff)}
                    </td>
                    <td style={{ ...ibTd, textAlign: 'right' }}>{c.quantity != null ? c.quantity.toLocaleString(undefined, { maximumFractionDigits: 2 }) : ''}</td>
                    <td style={{ ...ibTd, textAlign: 'right' }}>{fmt$(c.actual_value)}</td>
                    <td style={{ ...ibTd, textAlign: 'right' }}>{fmt$(c.monthly_income)}</td>
                    <td style={{ ...ibTd, textAlign: 'right' }}>{fmtPct(c.bucket_yield)}</td>
                    <td style={{ ...ibTd, textAlign: 'right', color: (c.gap_dollars || 0) > 0 ? 'var(--neg-2)' : 'var(--p-4caf50)', fontWeight: 600 }}>
                      {(c.gap_dollars || 0) > 0 ? '-' : '+'}{fmt$(Math.abs(c.gap_dollars || 0))}
                    </td>
                  </tr>
                  {isExpanded && bucketHoldings
                    .sort((a, b) => (b.current_value || 0) - (a.current_value || 0))
                    .map((h, hi) => (
                    <tr key={`${i}-${hi}`} style={{ background: 'rgba(255,255,255,0.02)', borderBottom: '1px solid var(--p-111)' }}>
                      <td style={{ ...ibTd, paddingLeft: 28, fontSize: '0.78rem' }}>
                        <span style={{ color: 'var(--accent-2)', fontWeight: 600 }}>{h.ticker}</span>
                        <span style={{ color: 'var(--p-667)', marginLeft: 6, fontSize: '0.72rem' }}>{h.description?.substring(0, 30)}</span>
                        {h.is_overridden && <span style={{ color: 'var(--accent)', marginLeft: 6, fontSize: '0.65rem', fontWeight: 600 }}>OVERRIDE</span>}
                      </td>
                      <td style={{ ...ibTd, textAlign: 'right', color: 'var(--p-667)' }}></td>
                      <td style={{ ...ibTd, textAlign: 'right', fontSize: '0.78rem' }}>{fmtPct(h.pct_of_portfolio)}</td>
                      <td style={{ ...ibTd, textAlign: 'right' }}></td>
                      <td style={{ ...ibTd, textAlign: 'right', fontSize: '0.78rem' }}>{h.quantity != null ? h.quantity.toLocaleString(undefined, { maximumFractionDigits: 2 }) : ''}</td>
                      <td style={{ ...ibTd, textAlign: 'right', fontSize: '0.78rem' }}>{fmt$(h.current_value)}</td>
                      <td style={{ ...ibTd, textAlign: 'right', fontSize: '0.78rem' }}>{fmt$(h.monthly_income)}</td>
                      <td style={{ ...ibTd, textAlign: 'right', fontSize: '0.78rem' }}>{fmtPct(h.annual_yield)}</td>
                      <td style={{ ...ibTd, textAlign: 'right' }}>
                        <select
                          value={h.bucket}
                          disabled={saving[h.ticker]}
                          onClick={e => e.stopPropagation()}
                          onChange={e => handleBucketChange(h.ticker, e.target.value)}
                          style={{
                            background: 'var(--p-0f172a)', color: 'var(--text)', border: '1px solid var(--p-334155)',
                            borderRadius: 4, padding: '2px 4px', fontSize: '0.7rem', cursor: 'pointer',
                            opacity: saving[h.ticker] ? 0.5 : 1,
                          }}
                        >
                          {bucketOpts.map(b => (
                            <option key={b} value={b}>{b}</option>
                          ))}
                          {h.is_overridden && <option value="__revert__">Reset to Auto-detect</option>}
                        </select>
                      </td>
                    </tr>
                  ))}
                </React.Fragment>
              )
            })}
          </tbody>
        </table>
      </div>

      {/* Excluded holdings */}
      {(() => {
        const excluded = holdings_detail?.filter(h => h.bucket === 'Excluded') || []
        if (!excluded.length) return null
        return (
          <div style={{
            background: 'rgba(97,97,97,0.08)', border: '1px solid var(--p-424242)',
            borderRadius: 8, padding: '0.75rem 1rem', marginTop: '1rem',
          }}>
            <div style={{ color: 'var(--text-dim-2)', fontWeight: 600, marginBottom: 8 }}>
              Excluded Holdings ({excluded.length})
            </div>
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <tbody>
                {excluded.map((h, i) => (
                  <tr key={i} style={{ borderBottom: '1px solid var(--p-263238)' }}>
                    <td style={{ ...ibTd, fontSize: '0.78rem' }}>
                      <span style={{ color: 'var(--accent-2)', fontWeight: 600 }}>{h.ticker}</span>
                      <span style={{ color: 'var(--p-667)', marginLeft: 6, fontSize: '0.72rem' }}>{h.description?.substring(0, 30)}</span>
                    </td>
                    <td style={{ ...ibTd, textAlign: 'right', fontSize: '0.78rem' }}>{fmt$(h.current_value)}</td>
                    <td style={{ ...ibTd, textAlign: 'right', fontSize: '0.78rem' }}>{fmt$(h.monthly_income)}</td>
                    <td style={{ ...ibTd, textAlign: 'right' }}>
                      <select
                        value="Excluded"
                        disabled={saving[h.ticker]}
                        onChange={e => handleBucketChange(h.ticker, e.target.value)}
                        style={{
                          background: 'var(--p-0f172a)', color: 'var(--text)', border: '1px solid var(--p-334155)',
                          borderRadius: 4, padding: '2px 4px', fontSize: '0.7rem', cursor: 'pointer',
                          opacity: saving[h.ticker] ? 0.5 : 1,
                        }}
                      >
                        {bucketOpts.map(b => (
                          <option key={b} value={b}>{b}</option>
                        ))}
                        <option value="__revert__">Reset to Auto-detect</option>
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      })()}

      {/* Unclassified — assign a bucket */}
      {(() => {
        const unclassified = holdings_detail?.filter(h => h.bucket === 'Unclassified') || []
        if (!unclassified.length) return null
        return (
          <div style={{
            background: 'rgba(255,202,40,0.08)', border: '1px solid var(--warning)',
            borderRadius: 8, padding: '0.75rem 1rem', marginTop: '1rem',
          }}>
            <div style={{ color: 'var(--p-ffca28)', fontWeight: 600, marginBottom: 4 }}>
              {fmtPct(data.unclassified_pct)} Unclassified ({unclassified.length})
            </div>
            <div style={{ color: 'var(--text-muted)', fontSize: '0.8rem', marginBottom: 8 }}>
              These holdings couldn't be auto-classified. Pick an income bucket for each one — your choice
              is saved as an override and takes priority over auto-detection.
            </div>
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <tbody>
                {unclassified
                  .sort((a, b) => (b.current_value || 0) - (a.current_value || 0))
                  .map((h, i) => (
                  <tr key={i} style={{ borderBottom: '1px solid var(--p-263238)' }}>
                    <td style={{ ...ibTd, fontSize: '0.78rem' }}>
                      <span style={{ color: 'var(--accent-2)', fontWeight: 600 }}>{h.ticker}</span>
                      <span style={{ color: 'var(--p-667)', marginLeft: 6, fontSize: '0.72rem' }}>{h.description?.substring(0, 30)}</span>
                    </td>
                    <td style={{ ...ibTd, textAlign: 'right', fontSize: '0.78rem' }}>{fmtPct(h.pct_of_portfolio)}</td>
                    <td style={{ ...ibTd, textAlign: 'right', fontSize: '0.78rem' }}>{fmt$(h.current_value)}</td>
                    <td style={{ ...ibTd, textAlign: 'right', fontSize: '0.78rem' }}>{fmt$(h.monthly_income)}</td>
                    <td style={{ ...ibTd, textAlign: 'right' }}>
                      <select
                        value=""
                        disabled={saving[h.ticker]}
                        onChange={e => { if (e.target.value) handleBucketChange(h.ticker, e.target.value) }}
                        style={{
                          background: 'var(--p-0f172a)', color: 'var(--text)', border: '1px solid var(--p-334155)',
                          borderRadius: 4, padding: '2px 4px', fontSize: '0.7rem', cursor: 'pointer',
                          opacity: saving[h.ticker] ? 0.5 : 1,
                        }}
                      >
                        <option value="">{saving[h.ticker] ? 'Saving...' : '— Assign bucket —'}</option>
                        {bucketOpts.map(b => (
                          <option key={b} value={b}>{b}</option>
                        ))}
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      })()}
    </div>
  )
}

// ─── Tab 5: Classifications ───────────────────────────────────────────────────

function ClassificationsTab({ pf }) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [holdings, setHoldings] = useState([])       // from exposure endpoint
  const [chartTicker, setChartTicker] = useState(null)
  const [overrides, setOverrides] = useState({})      // ticker -> [tags]
  const [sensOpts, setSensOpts] = useState({})         // tag -> display name
  const [saving, setSaving] = useState({})             // ticker -> true while saving
  const [editTicker, setEditTicker] = useState(null)   // which ticker is being edited
  const [editTags, setEditTags] = useState([])         // tags being edited
  const [filter, setFilter] = useState('all')          // all | overridden | auto | excluded

  const load = useCallback(() => {
    setLoading(true)
    setError(null)
    // Fetch exposure data and overrides in parallel
    Promise.all([
      pf('/api/macro/exposure', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({}),
      }).then(r => r.json()),
      pf('/api/macro/overrides').then(r => r.json()),
    ])
      .then(([exp, ovr]) => {
        if (exp.error) { setError(exp.error); return }
        setHoldings((exp.holdings_detail || []).sort((a, b) => a.ticker.localeCompare(b.ticker)))
        setOverrides(ovr.overrides || {})
        setSensOpts(ovr.sensitivity_options || {})
      })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [pf])

  useEffect(() => { load() }, [load])

  const handleSave = useCallback((ticker, tags) => {
    setSaving(s => ({ ...s, [ticker]: true }))
    pf('/api/macro/overrides', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ticker, sensitivity_tags: tags }),
    })
      .then(r => r.json())
      .then(d => {
        if (d.ok) {
          setOverrides(prev => ({ ...prev, [ticker]: tags }))
          setEditTicker(null)
          setEditTags([])
          // Refresh exposure data so scores update
          pf('/api/macro/exposure', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({}),
          }).then(r => r.json()).then(exp => {
            if (!exp.error) setHoldings((exp.holdings_detail || []).sort((a, b) => a.ticker.localeCompare(b.ticker)))
          })
        } else {
          alert(d.error || 'Save failed')
        }
      })
      .catch(e => alert(e.message))
      .finally(() => setSaving(s => ({ ...s, [ticker]: false })))
  }, [pf])

  const handleRevert = useCallback((ticker) => {
    setSaving(s => ({ ...s, [ticker]: true }))
    pf('/api/macro/overrides', {
      method: 'DELETE', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ticker }),
    })
      .then(r => r.json())
      .then(d => {
        if (d.ok) {
          setOverrides(prev => { const n = { ...prev }; delete n[ticker]; return n })
          if (editTicker === ticker) { setEditTicker(null); setEditTags([]) }
          // Refresh
          pf('/api/macro/exposure', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({}),
          }).then(r => r.json()).then(exp => {
            if (!exp.error) setHoldings((exp.holdings_detail || []).sort((a, b) => a.ticker.localeCompare(b.ticker)))
          })
        }
      })
      .catch(e => alert(e.message))
      .finally(() => setSaving(s => ({ ...s, [ticker]: false })))
  }, [pf, editTicker])

  if (loading) return <p style={{ color: 'var(--accent-2)' }}>Loading classifications...</p>
  if (error) return <p style={{ color: 'var(--neg-2)' }}>{error}</p>
  if (!holdings.length) return <p style={{ color: 'var(--text-dim-2)' }}>No holdings found.</p>

  const tagKeys = Object.keys(sensOpts).filter(k => k !== 'excluded').sort()

  const filtered = holdings.filter(h => {
    if (filter === 'overridden') return h.sensitivity_source === 'Override'
    if (filter === 'auto') return h.sensitivity_source !== 'Override' && h.macro_label !== 'Excluded'
    if (filter === 'excluded') return h.macro_label === 'Excluded'
    return true
  })

  const overrideCount = holdings.filter(h => h.sensitivity_source === 'Override').length
  const excludedCount = holdings.filter(h => h.macro_label === 'Excluded').length

  const barColors = {
    inflation_benefiting: '#4caf50', inflation_negative: '#ef5350', inflation_neutral: '#90a4ae',
    rate_sensitive_positive: '#66bb6a', rate_sensitive_negative: '#e57373', rate_sensitive_mild: '#ffb74d',
    commodity_linked: '#ffca28', safe_haven: '#42a5f5', growth_equity: '#ab47bc',
    excluded: '#616161', unclassified: '#555',
  }

  return (
    <div>
      {/* Summary */}
      <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', marginBottom: '1rem' }}>
        <div style={{ background: 'var(--p-1e293b)', border: '1px solid var(--p-334155)', borderRadius: 8, padding: '0.6rem 1rem', textAlign: 'center' }}>
          <div style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)' }}>Total Holdings</div>
          <div style={{ fontSize: '1.2rem', fontWeight: 700, color: 'var(--p-e0e8f0)' }}>{holdings.length}</div>
        </div>
        <div style={{ background: 'var(--p-1e293b)', border: '1px solid var(--p-334155)', borderRadius: 8, padding: '0.6rem 1rem', textAlign: 'center' }}>
          <div style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)' }}>Overridden</div>
          <div style={{ fontSize: '1.2rem', fontWeight: 700, color: 'var(--accent)' }}>{overrideCount}</div>
        </div>
        <div style={{ background: 'var(--p-1e293b)', border: '1px solid var(--p-334155)', borderRadius: 8, padding: '0.6rem 1rem', textAlign: 'center' }}>
          <div style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)' }}>Excluded</div>
          <div style={{ fontSize: '1.2rem', fontWeight: 700, color: 'var(--p-616161)' }}>{excludedCount}</div>
        </div>
      </div>

      {/* Filter */}
      <div style={{ marginBottom: '0.75rem', display: 'flex', gap: '0.5rem' }}>
        {[['all', 'All'], ['overridden', 'Overridden'], ['auto', 'Auto-classified'], ['excluded', 'Excluded']].map(([val, lbl]) => (
          <button key={val}
            onClick={() => setFilter(val)}
            style={{
              background: filter === val ? 'var(--p-1a237e)' : 'var(--p-1e293b)',
              color: filter === val ? 'var(--accent-2)' : 'var(--text-dim-2)',
              border: `1px solid ${filter === val ? 'var(--p-3949ab)' : 'var(--p-334155)'}`,
              borderRadius: 4, padding: '4px 12px', cursor: 'pointer', fontSize: '0.78rem',
            }}
          >{lbl}</button>
        ))}
      </div>

      <p style={{ color: 'var(--text-dim)', fontSize: '0.78rem', marginBottom: '0.75rem' }}>
        Override the auto-detected sensitivity classification for any holding, or exclude it from macro analysis entirely.
      </p>

      {/* Table */}
      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.82rem' }}>
          <thead>
            <tr style={{ borderBottom: '2px solid var(--p-334155)' }}>
              <th style={thStyle}>Ticker</th>
              <th style={thStyle}>Description</th>
              <th style={thStyle}>Source</th>
              <th style={thStyle}>Current Classification</th>
              <th style={{ ...thStyle, textAlign: 'center' }}>Score</th>
              <th style={{ ...thStyle, textAlign: 'center', minWidth: 260 }}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((h, i) => {
              const isEditing = editTicker === h.ticker
              const hasOverride = h.sensitivity_source === 'Override'
              const isSaving = saving[h.ticker]

              return (
                <tr key={i} style={{
                  borderBottom: '1px solid var(--p-1e293b)',
                  background: hasOverride ? 'rgba(100,181,246,0.06)' :
                    h.macro_label === 'Excluded' ? 'rgba(97,97,97,0.08)' : 'transparent',
                }}>
                  <td style={{ ...tdStyle, fontWeight: 600 }}><ChartLink ticker={h.ticker} onOpen={setChartTicker} /></td>
                  <td style={{ ...tdStyle, maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {h.description}
                  </td>
                  <td style={{ ...tdStyle }}>
                    <span style={{
                      background: hasOverride ? 'var(--p-1a237e)' : h.sensitivity_source === 'Unclassified' ? 'var(--danger-solid)' : 'var(--p-263238)',
                      color: hasOverride ? 'var(--accent-2)' : h.sensitivity_source === 'Unclassified' ? 'var(--p-ffcdd2)' : 'var(--text-muted)',
                      borderRadius: 4, padding: '2px 8px', fontSize: '0.72rem', fontWeight: 600,
                    }}>{h.sensitivity_source}</span>
                  </td>
                  <td style={tdStyle}>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 3 }}>
                      {h.sensitivity_tags?.map((tag, ti) => (
                        <span key={ti} style={{
                          background: barColors[tag] || 'var(--p-555)', color: 'var(--black)',
                          borderRadius: 4, padding: '1px 6px', fontSize: '0.7rem', fontWeight: 600,
                        }}>{(sensOpts[tag] || tag.replace(/_/g, ' '))}</span>
                      ))}
                    </div>
                  </td>
                  <td style={{ ...tdStyle, textAlign: 'center' }}>
                    {h.macro_score != null ? (
                      <span style={{
                        background: scoreBadgeColor(h.macro_score), color: 'var(--white)',
                        borderRadius: 4, padding: '2px 8px', fontWeight: 700, fontSize: '0.8rem',
                      }}>{fmtNum(h.macro_score)}</span>
                    ) : (
                      <span style={{ color: 'var(--p-616161)', fontSize: '0.8rem' }}>--</span>
                    )}
                  </td>
                  <td style={{ ...tdStyle, textAlign: 'center' }}>
                    {isEditing ? (
                      <div style={{ display: 'flex', gap: 4, alignItems: 'center', justifyContent: 'center', flexWrap: 'wrap' }}>
                        <select
                          multiple
                          value={editTags}
                          onChange={e => setEditTags(Array.from(e.target.selectedOptions, o => o.value))}
                          style={{
                            background: 'var(--p-0f172a)', color: 'var(--text)', border: '1px solid var(--p-334155)',
                            borderRadius: 4, padding: '2px 4px', fontSize: '0.75rem', minWidth: 140, minHeight: 60,
                          }}
                        >
                          {tagKeys.map(k => (
                            <option key={k} value={k}>{sensOpts[k]}</option>
                          ))}
                        </select>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
                          <button
                            disabled={!editTags.length || isSaving}
                            onClick={() => handleSave(h.ticker, editTags)}
                            style={{
                              background: 'var(--success-solid)', color: 'var(--white)', border: 'none', borderRadius: 4,
                              padding: '3px 10px', cursor: 'pointer', fontSize: '0.72rem',
                              opacity: (!editTags.length || isSaving) ? 0.5 : 1,
                            }}
                          >{isSaving ? '...' : 'Save'}</button>
                          <button
                            onClick={() => handleSave(h.ticker, ['excluded'])}
                            disabled={isSaving}
                            style={{
                              background: 'var(--p-424242)', color: 'var(--p-bbb)', border: 'none', borderRadius: 4,
                              padding: '3px 10px', cursor: 'pointer', fontSize: '0.72rem',
                              opacity: isSaving ? 0.5 : 1,
                            }}
                          >Exclude</button>
                          <button
                            onClick={() => { setEditTicker(null); setEditTags([]) }}
                            style={{
                              background: 'transparent', color: 'var(--text-dim-2)', border: '1px solid var(--p-334155)',
                              borderRadius: 4, padding: '3px 10px', cursor: 'pointer', fontSize: '0.72rem',
                            }}
                          >Cancel</button>
                        </div>
                      </div>
                    ) : (
                      <div style={{ display: 'flex', gap: 4, justifyContent: 'center' }}>
                        <button
                          onClick={() => { setEditTicker(h.ticker); setEditTags(h.sensitivity_tags || []) }}
                          style={{
                            background: 'var(--p-1a237e)', color: 'var(--accent-2)', border: '1px solid var(--p-3949ab)',
                            borderRadius: 4, padding: '3px 10px', cursor: 'pointer', fontSize: '0.72rem',
                          }}
                        >Edit</button>
                        {hasOverride && (
                          <button
                            disabled={isSaving}
                            onClick={() => handleRevert(h.ticker)}
                            style={{
                              background: 'var(--p-4a1c1c)', color: 'var(--p-ef9a9a)', border: '1px solid var(--p-6d2c2c)',
                              borderRadius: 4, padding: '3px 10px', cursor: 'pointer', fontSize: '0.72rem',
                              opacity: isSaving ? 0.5 : 1,
                            }}
                          >{isSaving ? '...' : 'Revert'}</button>
                        )}
                      </div>
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      {chartTicker && <FullChartModal ticker={chartTicker} onClose={() => setChartTicker(null)} />}
    </div>
  )
}

const ibTh = {
  textAlign: 'left', padding: '8px 10px', color: 'var(--text-dim-2)',
  fontSize: '0.75rem', fontWeight: 600, whiteSpace: 'nowrap',
}
const ibTd = {
  padding: '8px 10px', color: 'var(--text)', fontSize: '0.82rem',
}

// ─── Styles ───────────────────────────────────────────────────────────────────

const thStyle = {
  textAlign: 'left', padding: '6px 8px', color: 'var(--text-dim-2)',
  fontSize: '0.75rem', fontWeight: 600, whiteSpace: 'nowrap',
}
const tdStyle = {
  padding: '6px 8px', color: 'var(--text)', fontSize: '0.82rem',
}

// ─── Tab 6: Regime Quadrants (Markov Chain) ─────────────────────────────────

const QUAD_COLORS = { 1: '#4caf50', 2: '#ff9800', 3: '#ef5350', 4: '#42a5f5' }
const QUAD_BG     = { 1: 'rgba(76,175,80,0.08)', 2: 'rgba(255,152,0,0.08)', 3: 'rgba(239,83,80,0.08)', 4: 'rgba(66,165,245,0.08)' }
const QUAD_LABELS = { 1: 'Q1 Goldilocks', 2: 'Q2 Reflation', 3: 'Q3 Stagflation', 4: 'Q4 Deflation' }
const TILT_COLORS = { Best: '#4caf50', Good: '#81c784', Neutral: '#90a4ae', Avoid: '#ef5350', Underperform: '#ff9800' }
const QUAD_IDS = [1, 2, 3, 4]
const PROJECTION_KEYS = ['1_week', '2_week', '4_week', '8_week', '13_week']
const PROJECTION_LABELS = ['1 Week', '2 Weeks', '4 Weeks', '8 Weeks', '13 Weeks']
const FRED_CATEGORIES = [
  { key: 'growth', label: 'Growth Momentum (+ = accelerating / improving)', color: '#4caf50' },
  { key: 'inflation', label: 'Inflation Momentum (+ = accelerating)', color: '#ff9800' },
  { key: 'inflation_leading', label: 'Leading Inflation Signals (forecast only, not in quadrant)', color: '#ffb74d' },
  { key: 'financial', label: 'Financial Conditions', color: '#42a5f5' },
  { key: 'sentiment', label: 'Sentiment', color: '#b39ddb' },
]
const BRIER_HORIZONS = [
  { key: '1_week', label: '1-Week Forecast' },
  { key: '4_week', label: '1-Month Forecast' },
  { key: '8_week', label: '2-Month Forecast' },
]
const RESPONSIVE_PLOT_CONFIG = { responsive: true, displayModeBar: false }

function classifyQuadrant(growth, inflation) {
  if (growth > 0 && inflation <= 0) return 1
  if (growth > 0 && inflation > 0) return 2
  if (growth <= 0 && inflation > 0) return 3
  return 4
}

function getQuadrantShortName(q) {
  return QUAD_LABELS[q]?.split(' ').slice(1).join(' ') || `Q${q}`
}

// Marks which side of the page a number comes from: the headline (FRED
// economic data) or the forecast (market prices). Colors avoid the four
// quadrant colors so a tag is never read as a quadrant.
const SOURCE_TAGS = {
  econ: { label: 'Economic data', color: '#4dd0e1', title: 'Headline: FRED economic data (monthly)' },
  market: { label: 'Market prices', color: '#f48fb1', title: 'Forecast: market prices — SPY + XLI momentum vs. TIP / IEF (weekly)' },
}

function SourceTag({ kind, style }) {
  const tag = SOURCE_TAGS[kind]
  if (!tag) return null
  return (
    <span title={tag.title} style={{
      display: 'inline-block', fontSize: '0.6rem', fontWeight: 700, textTransform: 'uppercase', letterSpacing: 0.6,
      color: tag.color, border: `1px solid ${tag.color}66`, background: `${tag.color}14`, borderRadius: 4,
      padding: '1px 6px', verticalAlign: 'middle', whiteSpace: 'nowrap', lineHeight: 1.5, ...style,
    }}>
      {tag.label}
    </span>
  )
}

const STRENGTH_STYLE = {
  strong: { color: '#4caf50', label: 'Strong' },
  moderate: { color: '#ffb74d', label: 'Moderate' },
  weak: { color: '#90a4ae', label: 'Weak' },
}

function StrengthBadge({ side, style }) {
  if (!side?.level) return null
  const s = STRENGTH_STYLE[side.level]
  const title = side.level === 'weak'
    ? 'NOW is close to a quadrant border: a small change could move it to another quadrant.'
    : side.level === 'moderate'
      ? 'NOW is a fair distance from the borders, but not far.'
      : 'NOW is well clear of the quadrant borders.'
  return (
    <span title={title} style={{
      display: 'inline-block', fontSize: '0.6rem', fontWeight: 700, textTransform: 'uppercase', letterSpacing: 0.6,
      color: s.color, border: `1px solid ${s.color}66`, background: `${s.color}14`, borderRadius: 4,
      padding: '1px 6px', verticalAlign: 'middle', whiteSpace: 'nowrap', lineHeight: 1.5, ...style,
    }}>
      {s.label} reading
    </span>
  )
}

const VERDICT_STYLE = {
  strong: { color: '#4caf50', act: 'Reasonable to act', text: 'Both maps agree, both readings are clear of the quadrant borders, and both have held their quadrant. Tilting toward this quadrant is reasonable. Make the change in steps over a few weeks rather than all at once.' },
  moderate: { color: '#ffb74d', act: 'Small steps only', text: 'The maps agree, but at least one reading is close to a border or has only just arrived. Small tilts at most, and add to them only if the next update confirms.' },
  turn: { color: '#ffb74d', act: 'Watch, do not act yet', text: 'Market prices clearly point to a different quadrant while the economic data sits near a border. Markets often move first, so this can be an early sign of a turn. Wait for the economic data to move the same way (usually the next one or two monthly updates) before acting.' },
  conflict: { color: '#ef5350', act: 'Hold', text: 'Both maps are clear of their borders but in different quadrants. The economy and markets are telling different stories. There is no reliable direction to act on until one side changes.' },
  weak: { color: '#90a4ae', act: 'Hold', text: 'The readings are close to the quadrant borders or disagree, so the quadrant could change on the next update. This page does not make a strong case for changing your allocation right now.' },
}

function SignalSideRow({ label, tag, side, windowLabel }) {
  if (!side) return null
  const s = STRENGTH_STYLE[side.level]
  return (
    <tr style={{ borderBottom: '1px solid var(--grid-line)' }}>
      <td style={{ padding: '4px 8px', whiteSpace: 'nowrap' }}>
        <SourceTag kind={tag} style={{ marginRight: 6 }} />{label}
      </td>
      <td style={{ padding: '4px 8px', color: QUAD_COLORS[side.quadrant], fontWeight: 600, whiteSpace: 'nowrap' }}>{QUAD_LABELS[side.quadrant]}</td>
      <td style={{ padding: '4px 8px', color: s.color, fontWeight: 600 }}>
        {s.label} <span style={{ color: 'var(--text-dim)', fontWeight: 400 }}>
          ({side.distance.toFixed(2)} from the {side.weakerAxis} border)
        </span>
      </td>
      <td style={{ padding: '4px 8px', color: side.persistent ? 'var(--p-4caf50)' : 'var(--text-muted)' }}>
        {side.held} of last {side.window} {windowLabel}
      </td>
    </tr>
  )
}

function SignalStrengthCard({ signal, agreement }) {
  const { econ, market, verdict } = signal || {}
  if (!verdict) return null
  const v = VERDICT_STYLE[verdict.key]
  return (
    <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem', borderLeft: `4px solid ${v.color}` }}>
      <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'baseline', gap: '0.5rem 1rem', marginBottom: '0.4rem' }}>
        <span style={{ fontSize: '0.68rem', color: 'var(--text-dim-2)', textTransform: 'uppercase', letterSpacing: 1 }}>Signal Strength</span>
        <span style={{ fontSize: '1.05rem', fontWeight: 700, color: v.color }}>{verdict.label}</span>
        <span style={{ fontSize: '0.85rem', fontWeight: 600, color: 'var(--text-strong)' }}>→ {v.act}</span>
      </div>
      <p style={{ margin: '0 0 0.6rem', fontSize: '0.8rem', color: 'var(--text-muted)', lineHeight: 1.5 }}>{v.text}</p>
      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.78rem', color: 'var(--text-muted)' }}>
          <thead>
            <tr style={{ borderBottom: '1px solid var(--grid-line)', color: 'var(--text-dim-2)' }}>
              <th style={{ textAlign: 'left', padding: '4px 8px', fontWeight: 600 }}>Map</th>
              <th style={{ textAlign: 'left', padding: '4px 8px', fontWeight: 600 }}>Quadrant now</th>
              <th style={{ textAlign: 'left', padding: '4px 8px', fontWeight: 600 }} title="Distance of NOW from the nearest quadrant border, in Z-score units. Under 0.5 is weak, 0.5 to 1.0 moderate, 1.0 or more strong.">Strength</th>
              <th style={{ textAlign: 'left', padding: '4px 8px', fontWeight: 600 }} title="How many of the most recent readings were in the same quadrant as NOW.">Held its quadrant</th>
            </tr>
          </thead>
          <tbody>
            <SignalSideRow label="Economic Data Map" tag="econ" side={econ} windowLabel="monthly readings" />
            <SignalSideRow label="Market Price Map" tag="market" side={market} windowLabel="weeks" />
          </tbody>
        </table>
      </div>
      <div style={{ marginTop: '0.5rem', fontSize: '0.74rem', color: 'var(--text-dim)', lineHeight: 1.5 }}>
        {econ && (
          <>Maps <strong style={{ color: verdict.aligned ? 'var(--p-4caf50)' : 'var(--p-ff9800)' }}>{verdict.aligned ? 'agree' : 'disagree'}</strong>
          {agreement && <> (historically they agree in {agreement.agree_pct}% of months)</>}. </>
        )}
        Strength is the distance from the nearest border: under 0.5 weak, 0.5–1.0 moderate, 1.0+ strong (market readings are scaled by their own history so both maps use the same yardstick).
        Open <strong>How to read this page</strong> below for the full rules. This is an educational guide, not investment advice.
      </div>
    </div>
  )
}

const BACKTEST_SERIES = [
  { key: 'econ', label: 'Economic Data Map', color: '#4dd0e1', note: 'Holds the economic map quadrant’s favored asset' },
  { key: 'market', label: 'Market Price Map', color: '#f48fb1', note: 'Holds the market map quadrant’s favored asset' },
  { key: 'both_agree', label: 'Only when maps agree', color: '#ffd54f', note: 'Favored asset when both maps agree, otherwise the equal-weight mix' },
  { key: 'equal_weight', label: 'Equal weight of the four', color: '#90a4ae', note: 'QQQ, DBC, GLD and TLT, rebalanced weekly' },
  { key: 'spy', label: 'S&P 500 (SPY)', color: '#7e57c2', note: 'Buy and hold' },
]
const BACKTEST_HORIZONS = [1, 4, 13]

function shiftYears(dateStr, years) {
  const d = new Date(`${dateStr}T00:00:00`)
  d.setFullYear(d.getFullYear() + years)
  return d.toISOString().slice(0, 10)
}

function fmtPctCell(v, digits = 1) {
  return v == null ? '—' : `${v > 0 ? '+' : ''}${Number(v).toFixed(digits)}%`
}

function hitColor(v) {
  if (v == null) return 'var(--text-dim)'
  if (v >= 35) return 'var(--p-4caf50)'
  if (v >= 28) return 'var(--p-ff9800)'
  return 'var(--neg-2)'
}

function RegimeBacktestPanel({ pf }) {
  const [open, setOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [horizon, setHorizon] = useState(4)
  const [econVintage, setEconVintage] = useState('revised')

  const run = useCallback((overrides = {}) => {
    const body = { start: start || null, end: end || null, horizon_weeks: horizon, econ_vintage: econVintage, ...overrides }
    setLoading(true)
    setError(null)
    pf('/api/macro/quadrant/backtest', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
      .then(r => r.json())
      .then(d => {
        if (d.error) { setError(d.error); return }
        setResult(d)
        // Show the range actually used; limits come from the data every run.
        setStart(d.range.start)
        setEnd(d.range.end)
      })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [pf, start, end, horizon, econVintage])

  const bounds = result?.bounds
  const presets = bounds ? [
    { label: 'All data', s: bounds.start, e: bounds.end },
    { label: 'Last 10 years', s: shiftYears(bounds.end, -10), e: bounds.end },
    { label: 'Last 5 years', s: shiftYears(bounds.end, -5), e: bounds.end },
    { label: 'Last 2 years', s: shiftYears(bounds.end, -2), e: bounds.end },
  ] : []

  const series = result ? BACKTEST_SERIES.filter(sr => result.stats?.[sr.key]) : []
  const hitSources = result ? [
    result.hit_rates?.econ && { key: 'econ', label: 'Economic Data Map', tag: 'econ', row: result.hit_rates.econ },
    result.hit_rates?.market && { key: 'market', label: 'Market Price Map', tag: 'market', row: result.hit_rates.market },
  ].filter(Boolean) : []

  const inputStyle = { background: 'var(--surface)', color: 'var(--text)', border: '1px solid var(--border)', borderRadius: 4, padding: '3px 6px', fontSize: '0.8rem' }
  const th = { textAlign: 'left', padding: '4px 8px', color: 'var(--text-dim-2)', fontWeight: 600 }
  const td = { padding: '4px 8px' }

  return (
    <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem' }}>
      <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: '0.5rem' }}>
        <h3 style={{ color: 'var(--accent-2)', margin: 0, fontSize: '1rem' }}>Backtest: how well has each map worked?</h3>
        {!open && (
          <button type="button" className="btn btn-primary" onClick={() => { setOpen(true); run() }} disabled={loading}>
            Run backtest
          </button>
        )}
      </div>
      <p style={{ color: 'var(--text-dim)', fontSize: '0.75rem', margin: '0.4rem 0 0' }}>
        For each week, holds the quadrant&rsquo;s favored asset (Q1 QQQ, Q2 DBC, Q3 GLD, Q4 TLT) for the next week,
        and checks how often that asset beat the other three. The date range covers all the data available today and
        grows as new data arrives.
      </p>

      {open && (
        <div style={{ marginTop: '0.75rem' }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.5rem 0.75rem', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
            <label>From <input type="date" value={start} min={bounds?.start} max={bounds?.end} onChange={e => setStart(e.target.value)} style={inputStyle} /></label>
            <label>To <input type="date" value={end} min={bounds?.start} max={bounds?.end} onChange={e => setEnd(e.target.value)} style={inputStyle} /></label>
            <label>Hit-rate horizon{' '}
              <select value={horizon} onChange={e => setHorizon(Number(e.target.value))} style={inputStyle}>
                {BACKTEST_HORIZONS.map(h => <option key={h} value={h}>{h} week{h > 1 ? 's' : ''}</option>)}
              </select>
            </label>
            <label title="Revised: today's FRED values. As first published: each month's value as it was first released (ALFRED), i.e. what was actually known at the time.">
              Economic data{' '}
              <select value={econVintage} onChange={e => setEconVintage(e.target.value)} style={inputStyle}>
                <option value="revised">Revised (today&rsquo;s values)</option>
                <option value="first_release">As first published (ALFRED)</option>
              </select>
            </label>
            <button type="button" className="btn btn-primary" onClick={() => run()} disabled={loading}>
              {loading ? 'Running…' : 'Run backtest'}
            </button>
            {presets.map(p => (
              <button key={p.label} type="button" className="btn btn-secondary" disabled={loading}
                onClick={() => { setStart(p.s); setEnd(p.e); run({ start: p.s, end: p.e }) }}>
                {p.label}
              </button>
            ))}
          </div>
          {bounds && (
            <div style={{ fontSize: '0.72rem', color: 'var(--text-dim)', marginTop: 4 }}>
              Data available: {bounds.start} to {bounds.end}. Dates outside this range are moved to its edges.
            </div>
          )}
          {loading && !result && <p style={{ color: 'var(--accent-2)', fontSize: '0.8rem' }}>Downloading full price history and running the backtest…</p>}
          {error && <p style={{ color: 'var(--neg-2)', fontSize: '0.8rem' }}>{error}</p>}

          {result && (
            <div style={{ opacity: loading ? 0.5 : 1 }}>
              <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', margin: '0.6rem 0 0.3rem' }}>
                <strong style={{ color: 'var(--text-strong)' }}>{result.range.start} to {result.range.end}</strong>{' '}
                ({result.range.weeks.toLocaleString()} weeks)
                {result.agreement && <> — the maps agreed in {result.agreement.agree_pct}% of these weeks</>}
                {result.econ_available && (
                  <> · Economic map from <strong style={{ color: 'var(--text-strong)' }}>
                    {result.econ_vintage === 'first_release' ? 'first-published data (ALFRED)' : 'revised data'}
                  </strong></>
                )}
                {result.econ_vintage_info?.missing?.length > 0 && (
                  <> (first releases unavailable for {result.econ_vintage_info.missing.join(', ')})</>
                )}
              </div>

              <BacktestExplainer result={result} />

              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                  <thead>
                    <tr style={{ borderBottom: '1px solid var(--grid-line)' }}>
                      <th style={th}>Strategy</th><th style={th}>Annual return</th><th style={th}>Total</th>
                      <th style={th}>Worst drop</th><th style={th}>Volatility</th><th style={th}>How it works</th>
                    </tr>
                  </thead>
                  <tbody>
                    {series.map(sr => {
                      const st = result.stats[sr.key]
                      return (
                        <tr key={sr.key} style={{ borderBottom: '1px solid var(--grid-line)' }}>
                          <td style={{ ...td, color: sr.color, fontWeight: 600, whiteSpace: 'nowrap' }}>{sr.label}</td>
                          <td style={td}>{fmtPctCell(st.cagr_pct, 2)}</td>
                          <td style={td}>{fmtPctCell(st.total_pct)}</td>
                          <td style={td}>{fmtPctCell(st.max_drawdown_pct)}</td>
                          <td style={td}>{st.volatility_pct == null ? '—' : `${st.volatility_pct}%`}</td>
                          <td style={{ ...td, color: 'var(--text-dim)' }}>{sr.note}</td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>

              <Plot
                data={series.map(sr => ({
                  x: result.curve_dates, y: result.curves[sr.key], type: 'scatter', mode: 'lines',
                  name: sr.label, line: { color: sr.color, width: sr.key === 'equal_weight' || sr.key === 'spy' ? 1.2 : 2 },
                  hovertemplate: `${sr.label}: %{y:.2f}×<extra></extra>`,
                }))}
                layout={{
                  template: 'plotly_dark', paper_bgcolor: 'transparent', plot_bgcolor: '#0e1525',
                  margin: { l: 60, r: 20, t: 10, b: 40 }, height: 320,
                  yaxis: { title: 'Growth of $1 (log)', type: 'log', gridcolor: '#1a2233' },
                  xaxis: { gridcolor: '#1a2233' },
                  legend: { orientation: 'h', y: -0.15 },
                }}
                config={RESPONSIVE_PLOT_CONFIG}
                style={{ width: '100%', height: 320, marginTop: '0.5rem' }}
              />

              <div style={{ color: 'var(--text-strong)', fontWeight: 600, fontSize: '0.85rem', margin: '0.75rem 0 0.3rem' }}>
                Hit rate: favored asset was the best of the four over the next {result.horizon_weeks} week{result.horizon_weeks > 1 ? 's' : ''} (chance is 25%)
              </div>
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                  <thead>
                    <tr style={{ borderBottom: '1px solid var(--grid-line)' }}>
                      <th style={th}>Map</th><th style={th}>All weeks</th>
                      <th style={th}>Strong readings</th><th style={th}>Moderate</th><th style={th}>Weak</th>
                    </tr>
                  </thead>
                  <tbody>
                    {hitSources.map(src => (
                      <tr key={src.key} style={{ borderBottom: '1px solid var(--grid-line)' }}>
                        <td style={{ ...td, whiteSpace: 'nowrap' }}><SourceTag kind={src.tag} style={{ marginRight: 6 }} />{src.label}</td>
                        {['all', 'strong', 'moderate', 'weak'].map(k => (
                          <td key={k} style={td}>
                            <span style={{ color: hitColor(src.row[k]?.hit_pct), fontWeight: 600 }}>{fmtHit(src.row[k])}</span>
                            <span style={{ color: 'var(--text-dim)' }}> ({src.row[k]?.weeks || 0} wks)</span>
                          </td>
                        ))}
                      </tr>
                    ))}
                    {result.hit_rates?.agree && (
                      <tr style={{ borderBottom: '1px solid var(--grid-line)' }}>
                        <td style={td}>Weeks the maps agreed</td>
                        <td style={td} colSpan={4}>
                          <span style={{ color: hitColor(result.hit_rates.agree.hit_pct), fontWeight: 600 }}>{fmtHit(result.hit_rates.agree)}</span>
                          <span style={{ color: 'var(--text-dim)' }}> ({result.hit_rates.agree.weeks} wks). When they disagreed: market map </span>
                          <span style={{ color: hitColor(result.hit_rates.disagree.market.hit_pct), fontWeight: 600 }}>{fmtHit(result.hit_rates.disagree.market)}</span>
                          <span style={{ color: 'var(--text-dim)' }}>, economic map </span>
                          <span style={{ color: hitColor(result.hit_rates.disagree.econ.hit_pct), fontWeight: 600 }}>{fmtHit(result.hit_rates.disagree.econ)}</span>
                          <span style={{ color: 'var(--text-dim)' }}> ({result.hit_rates.disagree.market.weeks} wks)</span>
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>

              <details style={{ marginTop: '0.6rem', fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                <summary style={{ cursor: 'pointer', color: 'var(--accent-2)' }}>Average return of each asset by quadrant</summary>
                {['econ', 'market'].filter(k => result.by_quadrant?.[k]).map(k => (
                  <div key={k} style={{ overflowX: 'auto', marginTop: '0.5rem' }}>
                    <div style={{ marginBottom: 4 }}><SourceTag kind={k} style={{ marginRight: 6 }} />Average {result.horizon_weeks}-week return after each quadrant reading</div>
                    <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                      <thead>
                        <tr style={{ borderBottom: '1px solid var(--grid-line)' }}>
                          <th style={th}>Quadrant</th><th style={th}>Weeks</th>
                          {Object.entries(result.asset_labels).map(([a, label]) => <th key={a} style={th}>{label}</th>)}
                        </tr>
                      </thead>
                      <tbody>
                        {result.by_quadrant[k].map(row => (
                          <tr key={row.quadrant} style={{ borderBottom: '1px solid var(--grid-line)' }}>
                            <td style={{ ...td, color: QUAD_COLORS[row.quadrant], fontWeight: 600, whiteSpace: 'nowrap' }}>{row.name}</td>
                            <td style={td}>{row.weeks}</td>
                            {Object.keys(result.asset_labels).map(a => (
                              <td key={a} style={{ ...td, fontWeight: a === row.favored ? 700 : 400, color: a === row.favored ? 'var(--text-strong)' : undefined }}>
                                {fmtPctCell(row.avg_forward_pct[a], 2)}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ))}
                <div style={{ marginTop: 4, color: 'var(--text-dim)' }}>Bold marks the quadrant&rsquo;s favored asset.</div>
              </details>

              <p style={{ fontSize: '0.72rem', color: 'var(--text-dim)', lineHeight: 1.5, margin: '0.6rem 0 0' }}>
                How to read it: a map is useful if its hit rate is clearly above 25% and its strategy beats the equal-weight
                mix. If Strong readings hit more often than Weak ones, the Signal Strength card is worth trusting.
                Limits: the economic map uses each month only from the end of the following month (to allow for
                publication delays), but its Z-scores are scaled using the full history and later data revisions, so
                it looks somewhat better than it would have in real time. No trading costs or taxes are included. Past
                results do not guarantee future results; this is not investment advice.
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

// Plain-language takeaways for the selected range, worked out from the
// results so they stay true whatever dates are chosen.
function backtestTakeaways(result) {
  const st = result.stats || {}
  const hit = result.hit_rates || {}
  const out = []
  const mk = st.market, spy = st.spy, ew = st.equal_weight, ec = st.econ, both = st.both_agree
  const pct = v => `${Number(v).toFixed(1)}%`
  if (mk && spy) {
    const ret = Math.abs(mk.cagr_pct - spy.cagr_pct) < 0.5 ? 'about the same annual return as' : mk.cagr_pct > spy.cagr_pct ? 'a higher annual return than' : 'a lower annual return than'
    const dd = mk.max_drawdown_pct > spy.max_drawdown_pct ? 'a smaller' : 'a deeper'
    out.push(`Market Price Map: ${ret} SPY (${pct(mk.cagr_pct)} vs ${pct(spy.cagr_pct)} a year) with ${dd} worst drop (${pct(mk.max_drawdown_pct)} vs ${pct(spy.max_drawdown_pct)}).`)
  }
  if (ec && ew) {
    out.push(`Economic Data Map: ${pct(ec.cagr_pct)} a year vs ${pct(ew.cagr_pct)} for the equal-weight mix, worst drop ${pct(ec.max_drawdown_pct)}.${mk && ec.cagr_pct < mk.cagr_pct ? ' It trailed the market map here: economic data is published with a delay, so it tends to switch after markets have moved.' : mk ? ' It beat the market map here: in this range the slower, steadier economic signal worked better than following prices.' : ''}`)
  }
  if (both && ew) {
    out.push(`Only when maps agree: ${pct(both.cagr_pct)} a year — ${both.cagr_pct > ew.cagr_pct ? 'agreement helped' : 'agreement did not help'} compared with the equal-weight mix (${pct(ew.cagr_pct)}).`)
  }
  if (ew) {
    out.push(`Equal weight is the bar to beat: ${pct(ew.cagr_pct)} a year with ${ew.volatility_pct}% volatility and a ${pct(ew.max_drawdown_pct)} worst drop.`)
  }
  const m = hit.market?.all?.hit_pct, e = hit.econ?.all?.hit_pct
  if (m != null) {
    const near = Math.max(m, e ?? 0) < 30
    out.push(`Hit rate: the favored asset was the best of the four ${pct(m)} of the time for the market map${e != null ? ` and ${pct(e)} for the economic map` : ''}, against 25% by chance${near ? ' — close to luck, so any edge comes mostly from avoiding bad periods rather than picking winners' : ''}.`)
  }
  return out
}

function BacktestExplainer({ result }) {
  const li = { marginBottom: 3 }
  return (
    <details style={{ margin: '0.25rem 0 0.6rem', fontSize: '0.78rem', color: 'var(--text-muted)', lineHeight: 1.55, borderLeft: '3px solid var(--accent-2)', paddingLeft: '0.75rem' }}>
      <summary style={{ cursor: 'pointer', color: 'var(--accent-2)', fontWeight: 600 }}>What am I looking at?</summary>
      <p style={{ margin: '0.5rem 0' }}>
        The backtest answers one question: <strong>if you had followed each map&rsquo;s quadrant every week, what would
        $1 have grown into?</strong> Each week it checks the quadrant, buys that quadrant&rsquo;s favored asset (Q1 Goldilocks
        → QQQ, Q2 Reflation → DBC, Q3 Stagflation → GLD, Q4 Deflation → TLT), holds it for one week, then checks again.
        Economic data for a month is only used from the end of the following month, when it would have been published.
      </p>
      <div style={{ color: 'var(--text-strong)', fontWeight: 600 }}>The lines</div>
      <ul style={{ margin: '0.2rem 0 0.5rem', paddingLeft: '1.1rem' }}>
        <li style={li}><strong style={{ color: '#4dd0e1' }}>Economic Data Map</strong> — follows the FRED headline quadrant.</li>
        <li style={li}><strong style={{ color: '#f48fb1' }}>Market Price Map</strong> — follows the market-price quadrant (the one the forecast uses).</li>
        <li style={li}><strong style={{ color: '#ffd54f' }}>Only when maps agree</strong> — holds the favored asset only when both maps show the same quadrant; otherwise splits evenly across all four.</li>
        <li style={li}><strong style={{ color: '#90a4ae' }}>Equal weight of the four</strong> — ignores the quadrants and holds 25% each of QQQ, DBC, GLD and TLT. The &ldquo;do nothing clever&rdquo; baseline.</li>
        <li style={li}><strong style={{ color: '#7e57c2' }}>S&amp;P 500 (SPY)</strong> — buy and hold, for comparison.</li>
      </ul>
      <div style={{ color: 'var(--text-strong)', fontWeight: 600 }}>Reading the chart</div>
      <ul style={{ margin: '0.2rem 0 0.5rem', paddingLeft: '1.1rem' }}>
        <li style={li}>The vertical axis is the <strong>value of $1</strong>: a line ending near 8.5 means $1 became about $8.50.</li>
        <li style={li}>The axis is <strong>logarithmic</strong>, so each step up is a multiple, and a steady slope means steady compounding. Labels below 1 such as 9, 8, 7 mean 0.9, 0.8, 0.7.</li>
        <li style={li}>Where lines spread apart, one approach was pulling ahead; where they run together, the choice did not matter much. Look at crises (2008–2009, 2020, 2022) to see which approaches protected you.</li>
      </ul>
      <div style={{ color: 'var(--text-strong)', fontWeight: 600 }}>The table</div>
      <ul style={{ margin: '0.2rem 0 0.5rem', paddingLeft: '1.1rem' }}>
        <li style={li}><strong>Annual return</strong> — average yearly growth (CAGR). <strong>Total</strong> — the whole period; +756% means $1 became about $8.56.</li>
        <li style={li}><strong>Worst drop</strong> — the largest fall from a peak to a low: how painful the worst stretch would have been to live through.</li>
        <li style={li}><strong>Volatility</strong> — how much returns bounce around each year; lower is a smoother ride.</li>
      </ul>
      <div style={{ color: 'var(--text-strong)', fontWeight: 600 }}>What this range shows</div>
      <ul style={{ margin: '0.2rem 0 0.5rem', paddingLeft: '1.1rem' }}>
        {backtestTakeaways(result).map(t => <li key={t} style={li}>{t}</li>)}
      </ul>
      <div style={{ color: 'var(--text-strong)', fontWeight: 600 }}>Caveats</div>
      <ul style={{ margin: '0.2rem 0 0', paddingLeft: '1.1rem' }}>
        <li style={li}>One event can drive the result. Much of the market map&rsquo;s historical lead came from 2008–2009, when it moved to Q4 Deflation early and held Treasuries. Use <strong>Last 10 years</strong> or <strong>Last 5 years</strong> to see whether an edge holds up without that crisis.</li>
        <li style={li}>No trading costs or taxes, even though these strategies can switch often.</li>
        <li style={li}>The economic map&rsquo;s scores use revised data that was not available in real time, which flatters it.</li>
        <li style={li}>It shows how these rules would have done in the past, not how they will do next.</li>
      </ul>
    </details>
  )
}

function fmtHit(row) {
  return row?.hit_pct == null ? '—' : `${row.hit_pct}%`
}

function getMaxProjectionQuadrant(projection = {}) {
  return QUAD_IDS.reduce((best, q) => (
    (projection[`Q${q}`] || 0) > (projection[`Q${best}`] || 0) ? q : best
  ), 1)
}

// Band check under the Brier cards: for each horizon, how often each quad
// actually happened vs the range its logged 95% bands (plus sampling noise)
// allow. Only predictions logged with a band count; most are past weeks
// replayed from the labels known at the time (backend regime_replay).
function BandCheckPanel({ checks }) {
  const pct = v => `${(v * 100).toFixed(0)}%`
  return (
    <div style={{ marginTop: '0.75rem' }}>
      <div style={{ fontSize: '0.75rem', color: 'var(--text-dim-2)', fontWeight: 600, marginBottom: '0.3rem', textTransform: 'uppercase', letterSpacing: 1 }}>
        Band check
      </div>
      <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginBottom: '0.5rem', lineHeight: 1.5 }}>
        How often each quadrant actually happened, against the range its 95% bands allow once the luck of a limited number
        of predictions is added. If the bands are honest, the realized share lands inside about 95% of the time.
        Replayed weeks are past predictions rebuilt from the market data known that week, without the FRED tilts; the
        Brier scores above use live predictions only.
      </div>
      <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
        {BRIER_HORIZONS.map(({ key, label }) => {
          const c = checks[key]
          if (!c) return null
          const box = {
            flex: 1, minWidth: 220, background: 'var(--p-0e1525)', borderRadius: 8,
            padding: '0.6rem 0.75rem', border: '1px solid var(--grid-line)',
          }
          if (c.status !== 'ok') {
            return (
              <div key={key} style={{ ...box, textAlign: 'center' }}>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-dim-2)', marginBottom: 4 }}>{label}</div>
                <div style={{ fontSize: '0.9rem', color: 'var(--p-666)' }}>Collecting data...</div>
                <div style={{ fontSize: '0.65rem', color: 'var(--p-555)', marginTop: 4 }}>
                  {c.n} of {c.min_n} predictions scored with a band
                </div>
              </div>
            )
          }
          const allIn = c.inside === 4
          return (
            <div key={key} style={box}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.75rem', marginBottom: 4 }}>
                <span style={{ color: 'var(--text-dim-2)' }}>{label}</span>
                <span style={{ color: allIn ? 'var(--p-4caf50)' : 'var(--p-ff9800)', fontWeight: 600 }}>
                  {c.inside} of 4 inside · {c.n} scored
                </span>
              </div>
              <div style={{ fontSize: '0.65rem', color: 'var(--p-666)', marginBottom: 4 }}>
                {c.replayed ? `${c.replayed} replayed, ${c.n - c.replayed} live` : `${c.n} live`}
              </div>
              <table style={{ width: '100%', fontSize: '0.7rem', borderCollapse: 'collapse' }}>
                <thead>
                  <tr style={{ color: 'var(--text-muted)' }}>
                    <td style={{ padding: '2px 0' }}>Quad</td>
                    <td style={{ textAlign: 'right' }}>Predicted</td>
                    <td style={{ textAlign: 'right' }}>Range</td>
                    <td style={{ textAlign: 'right' }}>Happened</td>
                  </tr>
                </thead>
                <tbody>
                  {QUAD_IDS.map(q => {
                    const r = c.quads?.[`Q${q}`]
                    if (!r) return null
                    return (
                      <tr key={q}>
                        <td style={{ padding: '2px 0', color: QUAD_COLORS[q] }}>Q{q} {getQuadrantShortName(q)}</td>
                        <td style={{ textAlign: 'right', color: 'var(--text-dim-2)' }}>{pct(r.predicted)}</td>
                        <td style={{ textAlign: 'right', color: 'var(--text-muted)' }}>{pct(r.lo)}–{pct(r.hi)}</td>
                        <td style={{ textAlign: 'right', fontWeight: 600, color: r.inside ? 'var(--p-4caf50)' : 'var(--p-ff9800)' }}>
                          {pct(r.realized)} {r.inside ? '✓' : '✗'}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )
        })}
      </div>
    </div>
  )
}

// Asset Class Performance by Quadrant, measured: each ETF's average return in
// the week after a Friday in each market quadrant, annualized. Cells are
// colored by rank within the quadrant; the old rule-of-thumb rating is kept in
// the tooltip.
const RULE_OF_THUMB_KEY = { Staples: 'Healthcare/Staples' }

function MeasuredAssetTable({ stats, tilts, currentQuadrant }) {
  const classes = stats.classes || []
  const rankedCount = classes.filter(c => c.ranked).length
  const signed = v => `${v > 0 ? '+' : ''}${v.toFixed(1)}%`
  const rankColor = (rank) => {
    if (!rank) return 'var(--text-dim-2)'
    if (rank === 1) return 'var(--p-4caf50)'
    if (rank === rankedCount) return 'var(--neg-2)'
    return 'var(--text-dim-2)'
  }
  return (
    <>
      <table style={{ width: '100%', fontSize: '0.82rem', borderCollapse: 'collapse' }}>
        <thead>
          <tr style={{ borderBottom: '1px solid var(--grid-line)' }}>
            <th style={{ ...thStyle, textAlign: 'left' }}>Asset Class</th>
            {QUAD_IDS.map(q => (
              <th key={q} style={{
                ...thStyle, textAlign: 'center',
                color: q === currentQuadrant ? QUAD_COLORS[q] : 'var(--text-dim-2)',
                fontWeight: q === currentQuadrant ? 700 : 600,
              }}>
                Q{q}{q === currentQuadrant ? ' *' : ''}
                <div style={{ fontSize: '0.62rem', fontWeight: 400, color: 'var(--text-muted)' }}>
                  {stats.quadrants?.[`Q${q}`]?.weeks ?? 0} wks
                </div>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {classes.map(({ label, ticker, ranked }) => (
            <tr key={ticker} style={{ borderBottom: '1px solid var(--p-0a1628)', opacity: ranked ? 1 : 0.75 }}>
              <td style={{ ...tdStyle, fontWeight: 600 }}>
                {label} <span style={{ fontWeight: 400, color: 'var(--text-muted)', fontSize: '0.72rem' }}>({ticker})</span>
              </td>
              {QUAD_IDS.map(q => {
                const c = stats.quadrants?.[`Q${q}`]?.assets?.[ticker]
                const isCurrentQ = q === currentQuadrant
                const rule = tilts?.[q]?.[RULE_OF_THUMB_KEY[label] || label]
                const cellStyle = {
                  ...tdStyle, textAlign: 'center',
                  background: isCurrentQ ? `${QUAD_COLORS[q]}10` : 'transparent',
                }
                if (!c || c.ann_return == null) {
                  return <td key={q} style={{ ...cellStyle, color: 'var(--text-muted)' }} title={`Only ${c?.weeks ?? 0} weeks of data`}>--</td>
                }
                const title = [
                  `${label} (${ticker}) in Q${q}: ${signed(c.ann_return)} a year on average`,
                  `95% range of that average: ${signed(c.ann_return_lo)} to ${signed(c.ann_return_hi)}`,
                  `Volatility ${c.ann_vol.toFixed(1)}% a year · rose in ${c.hit_pct.toFixed(0)}% of weeks · ${c.weeks} weeks`,
                  c.rank ? `Rank ${c.rank} of ${rankedCount} in this quadrant` : 'Reference only (not ranked)',
                  rule ? `Rule of thumb: ${fitReading(rule)}` : null,
                ].filter(Boolean).join('\n')
                return (
                  <td key={q} style={{ ...cellStyle, color: ranked ? rankColor(c.rank) : 'var(--text-dim-2)', fontWeight: isCurrentQ || c.rank === 1 ? 700 : 400 }} title={title}>
                    {signed(c.ann_return)}
                    <div style={{ fontSize: '0.62rem', fontWeight: 400, color: 'var(--text-muted)' }}>
                      up {c.hit_pct.toFixed(0)}% of wks
                    </div>
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div style={{ fontSize: '0.68rem', color: 'var(--text-muted)', marginTop: '0.4rem', lineHeight: 1.5 }}>
        Average return in the week after each Friday in that market quadrant, annualized
        {stats.range?.start ? `, ${stats.range.start.slice(0, 4)}–${stats.range.end.slice(0, 4)}` : ''}.
        Green = best of the five in that quadrant, red = worst. Hover a cell for its range, volatility and the old rule-of-thumb rating.
        Averages over a few hundred weeks are noisy: a range that crosses zero is not a reliable edge.
      </div>
    </>
  )
}

// 95% credible band for one quad at one horizon, as "12–55%"; null when the
// backend sent no bands (older cache or the band step failed).
function formatProjectionBand(band) {
  if (!band || band.lo == null || band.hi == null) return null
  return `${(band.lo * 100).toFixed(0)}–${(band.hi * 100).toFixed(0)}%`
}

function QuadrantTab({ pf }) {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [data, setData] = useState(null)

  const load = useCallback(() => {
    setLoading(true)
    setError(null)
    pf('/api/macro/quadrant', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({}),
    })
      .then(r => r.json())
      .then(d => { if (d.error) setError(d.error); else setData(d) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [pf])

  useEffect(() => { load() }, [load])

  // Measured asset returns per quadrant (full ETF history, cached 6h on the
  // server). Loaded on its own so a slow price download never holds up the tab.
  const [assetStats, setAssetStats] = useState(null)
  const [assetStatsState, setAssetStatsState] = useState('loading')
  useEffect(() => {
    let cancelled = false
    pf('/api/macro/quadrant/asset-stats')
      .then(r => r.json())
      .then(d => {
        if (cancelled) return
        if (d.error) { setAssetStatsState('error') } else { setAssetStats(d); setAssetStatsState('ok') }
      })
      .catch(() => { if (!cancelled) setAssetStatsState('error') })
    return () => { cancelled = true }
  }, [pf])

  const safeData = data || {}
  const h = safeData.history || {}
  const gScores = h.growth_scores || []
  const iScores = h.inflation_scores || []
  const quads = h.quadrants || []
  const dates = h.dates || []
  const tm = safeData.transition_matrix || []       // adjusted (current-week-specific)
  const stm = safeData.static_transition_matrix || tm // historical baseline
  const tc = safeData.transition_counts || []
  const proj = safeData.projections || {}
  const projBands = safeData.projection_bands || {}
  const projBandsLevel = Math.round((safeData.projection_bands_meta?.level || 0.95) * 100)
  const currentQuadrant = safeData.current_quadrant || 1
  const transitionAnchorQuadrant = safeData.transition_anchor_quadrant || currentQuadrant
  const transitionAnchorName = safeData.transition_anchor_name || safeData.current_quadrant_name || QUAD_LABELS[transitionAnchorQuadrant]
  const statesAligned = safeData.states_aligned !== false
  // Without a FRED key the headline falls back to market prices.
  const headlineSource = safeData.classification_source === 'FRED' ? 'econ' : 'market'
  const quadLabels = useMemo(() => QUAD_IDS.map(q => QUAD_LABELS[q]), [])
  const currentTransitionRow = tm[transitionAnchorQuadrant - 1] || []
  const maxAdjustedTransitionProb = useMemo(
    () => Math.max(0, ...currentTransitionRow.map(v => (v || 0) * 100)),
    [currentTransitionRow]
  )

  const scatterMeta = useMemo(() => {
    const allG = gScores.filter(v => v != null)
    const allI = iScores.filter(v => v != null)
    const currentMarketGrowth = safeData.market_growth_score ?? safeData.growth_score ?? 0
    const currentMarketInflation = safeData.market_inflation_score ?? safeData.inflation_score ?? 0
    const paddedGrowth = [...allG, currentMarketGrowth]
    const paddedInflation = [...allI, currentMarketInflation]
    const gMin = Math.min(...paddedGrowth) - 2
    const gMax = Math.max(...paddedGrowth) + 2
    const iMin = Math.min(...paddedInflation) - 2
    const iMax = Math.max(...paddedInflation) + 2
    const marketCurrentQuadrant = classifyQuadrant(currentMarketGrowth, currentMarketInflation)

    return {
      currentMarketGrowth,
      currentMarketInflation,
      marketCurrentQuadrant,
      gMin,
      gMax,
      iMin,
      iMax,
      traces: [
        {
          x: gScores,
          y: iScores,
          mode: 'markers',
          marker: { size: 5, color: quads.map(q => QUAD_COLORS[q]), opacity: 0.35 },
          text: dates.map((d, i) => `${d}<br>${QUAD_LABELS[quads[i]]}<br>Growth: ${gScores[i]?.toFixed(2)}%<br>Inflation: ${iScores[i]?.toFixed(2)}%`),
          hoverinfo: 'text',
          name: 'Historical',
        },
        {
          x: [currentMarketGrowth],
          y: [currentMarketInflation],
          mode: 'markers+text',
          marker: { size: 18, color: QUAD_COLORS[marketCurrentQuadrant], symbol: 'diamond', line: { width: 2, color: '#fff' } },
          text: ['NOW'],
          textposition: 'top center',
          textfont: { color: '#fff', size: 12, family: 'monospace' },
          hoverinfo: 'text',
          hovertext: `Current market-proxy state: ${QUAD_LABELS[marketCurrentQuadrant]}<br>Growth: ${currentMarketGrowth.toFixed(2)}%<br>Inflation: ${currentMarketInflation.toFixed(2)}%`,
          name: 'Current Market Proxy',
        },
      ],
      annotations: [
        { x: gMax * 0.7, y: iMin * 0.7, text: 'Q1 Goldilocks', showarrow: false, font: { color: QUAD_COLORS[1], size: 13, family: 'monospace' }, opacity: 0.7 },
        { x: gMax * 0.7, y: iMax * 0.7, text: 'Q2 Reflation', showarrow: false, font: { color: QUAD_COLORS[2], size: 13, family: 'monospace' }, opacity: 0.7 },
        { x: gMin * 0.7, y: iMax * 0.7, text: 'Q3 Stagflation', showarrow: false, font: { color: QUAD_COLORS[3], size: 13, family: 'monospace' }, opacity: 0.7 },
        { x: gMin * 0.7, y: iMin * 0.7, text: 'Q4 Deflation', showarrow: false, font: { color: QUAD_COLORS[4], size: 13, family: 'monospace' }, opacity: 0.7 },
      ],
    }
  }, [safeData.growth_score, safeData.inflation_score, safeData.market_growth_score, safeData.market_inflation_score, dates, gScores, iScores, quads])

  // Economic-data (FRED) map: the headline's growth and inflation composites,
  // one point per month, with the last 12 months traced and today's headline
  // as NOW. Same quadrant rules and colors as the market-price map.
  const fredHistory = safeData.fred_history
  const fredNowGrowth = safeData.fred_growth_z
  const fredNowInflation = safeData.fred_inflation_z
  const fredMap = useMemo(() => {
    const months = fredHistory?.months || []
    if (!months.length || fredNowGrowth == null || fredNowInflation == null) return null
    const g = fredHistory.growth
    const i = fredHistory.inflation
    const q = fredHistory.quadrants
    const pad = 0.5
    const gMin = Math.min(...g, fredNowGrowth) - pad
    const gMax = Math.max(...g, fredNowGrowth) + pad
    const iMin = Math.min(...i, fredNowInflation) - pad
    const iMax = Math.max(...i, fredNowInflation) + pad
    const nowQuadrant = classifyQuadrant(fredNowGrowth, fredNowInflation)
    const trail = 12
    const trailMonths = months.slice(-trail)
    const trailG = g.slice(-trail)
    const trailI = i.slice(-trail)
    return {
      firstYear: months[0].slice(0, 4),
      lastYear: months[months.length - 1].slice(0, 4),
      count: months.length,
      nowQuadrant,
      gMin, gMax, iMin, iMax,
      traces: [
        {
          x: g, y: i,
          mode: 'markers',
          marker: { size: 6, color: q.map(v => QUAD_COLORS[v]), opacity: 0.4 },
          text: months.map((m, k) => `${m}<br>${QUAD_LABELS[q[k]]}<br>Growth Z: ${g[k].toFixed(2)}<br>Inflation Z: ${i[k].toFixed(2)}`),
          hoverinfo: 'text',
          name: 'Monthly history',
        },
        {
          x: [...trailG, fredNowGrowth], y: [...trailI, fredNowInflation],
          mode: 'lines+markers',
          line: { color: 'rgba(255,255,255,0.45)', width: 1.5 },
          marker: { size: 7, color: [...trailG.map((v, k) => QUAD_COLORS[classifyQuadrant(v, trailI[k])]), QUAD_COLORS[nowQuadrant]], line: { width: 1, color: '#fff' } },
          text: [...trailMonths.map((m, k) => `${m} (last 12 months)<br>${QUAD_LABELS[classifyQuadrant(trailG[k], trailI[k])]}<br>Growth Z: ${trailG[k].toFixed(2)}<br>Inflation Z: ${trailI[k].toFixed(2)}`), 'NOW'],
          hoverinfo: 'text',
          name: 'Last 12 months',
        },
        {
          x: [fredNowGrowth], y: [fredNowInflation],
          mode: 'markers+text',
          marker: { size: 18, color: QUAD_COLORS[nowQuadrant], symbol: 'diamond', line: { width: 2, color: '#fff' } },
          text: ['NOW'],
          textposition: 'top center',
          textfont: { color: '#fff', size: 12, family: 'monospace' },
          hoverinfo: 'text',
          hovertext: `Headline today: ${QUAD_LABELS[nowQuadrant]}<br>Growth Z: ${Number(fredNowGrowth).toFixed(2)}<br>Inflation Z: ${Number(fredNowInflation).toFixed(2)}`,
          name: 'Headline now',
        },
      ],
      annotations: [
        { x: gMax * 0.7, y: iMin * 0.7, text: 'Q1 Goldilocks', showarrow: false, font: { color: QUAD_COLORS[1], size: 13, family: 'monospace' }, opacity: 0.7 },
        { x: gMax * 0.7, y: iMax * 0.7, text: 'Q2 Reflation', showarrow: false, font: { color: QUAD_COLORS[2], size: 13, family: 'monospace' }, opacity: 0.7 },
        { x: gMin * 0.7, y: iMax * 0.7, text: 'Q3 Stagflation', showarrow: false, font: { color: QUAD_COLORS[3], size: 13, family: 'monospace' }, opacity: 0.7 },
        { x: gMin * 0.7, y: iMin * 0.7, text: 'Q4 Deflation', showarrow: false, font: { color: QUAD_COLORS[4], size: 13, family: 'monospace' }, opacity: 0.7 },
      ],
    }
  }, [fredHistory, fredNowGrowth, fredNowInflation])

  // How much to trust today's reading: distance from the quadrant borders,
  // whether each map has stayed in its quadrant, and whether they agree.
  const signal = useMemo(() => {
    const quadsNow = quads.filter(q => q != null)
    const market = sideStrength({
      growth: scatterMeta.currentMarketGrowth,
      inflation: scatterMeta.currentMarketInflation,
      growthScale: robustScale(gScores),
      inflationScale: robustScale(iScores),
      recentQuadrants: quadsNow.slice(-4),
    })
    let econ = null
    if (safeData.classification_source === 'FRED' && fredHistory?.months?.length && fredNowGrowth != null && fredNowInflation != null) {
      const recent = fredHistory.growth.slice(-2).map((g, k) => classifyQuadrant(g, fredHistory.inflation.slice(-2)[k]))
      econ = sideStrength({
        growth: Number(fredNowGrowth),
        inflation: Number(fredNowInflation),
        recentQuadrants: [...recent, classifyQuadrant(Number(fredNowGrowth), Number(fredNowInflation))],
      })
    }
    return { econ, market, verdict: signalVerdict(econ, market) }
  }, [safeData.classification_source, fredHistory, fredNowGrowth, fredNowInflation, scatterMeta.currentMarketGrowth, scatterMeta.currentMarketInflation, gScores, iScores, quads])

  const fredDisplay = useMemo(() => {
    if (!safeData.fred_indicators) return null
    const entries = Object.entries(safeData.fred_indicators)
    return {
      entries,
      growthCount: entries.filter(([, value]) => value.category === 'growth').length,
      inflationCount: entries.filter(([, value]) => value.category === 'inflation').length,
      leadingCount: entries.filter(([, value]) => value.category === 'inflation_leading').length,
      groupedEntries: FRED_CATEGORIES.map(category => ({
        ...category,
        entries: entries.filter(([, value]) => value.category === category.key),
      })).filter(category => category.entries.length > 0),
    }
  }, [safeData.fred_indicators])
  const entries = fredDisplay?.entries || []
  const growthCount = fredDisplay?.growthCount || 0
  const inflationCount = fredDisplay?.inflationCount || 0
  const leadingCount = fredDisplay?.leadingCount || 0
  const categories = fredDisplay?.groupedEntries || []

  const adjustedTransitionCards = useMemo(() => (
    QUAD_IDS.map(q => {
      const adjustedProb = (tm[transitionAnchorQuadrant - 1]?.[q - 1] || 0) * 100
      const historicalProb = (stm[transitionAnchorQuadrant - 1]?.[q - 1] || 0) * 100
      return {
        q,
        adjustedProb,
        historicalProb,
        delta: adjustedProb - historicalProb,
        isSelf: q === transitionAnchorQuadrant,
        isMax: adjustedProb === maxAdjustedTransitionProb,
      }
    })
  ), [maxAdjustedTransitionProb, stm, tm, transitionAnchorQuadrant])

  const heatmapAnnotations = useMemo(() => (
    stm.flatMap((row, ri) => row.map((value, ci) => ({
      x: quadLabels[ci],
      y: ri === transitionAnchorQuadrant - 1 ? `> ${quadLabels[ri]}` : quadLabels[ri],
      text: ri === transitionAnchorQuadrant - 1
        ? `<b>${(value * 100).toFixed(1)}%</b><br><span style="font-size:9px">(${tc[ri]?.[ci] || 0})</span>`
        : `${(value * 100).toFixed(1)}%<br><span style="font-size:9px">(${tc[ri]?.[ci] || 0})</span>`,
      showarrow: false,
      font: {
        color: ri === transitionAnchorQuadrant - 1 ? '#fff' : '#b0bec5',
        size: ri === transitionAnchorQuadrant - 1 ? 13 : 11,
      },
    })))
  ), [quadLabels, stm, tc, transitionAnchorQuadrant])

  const projectionDisplay = useMemo(() => ({
    eightWeekMaxQ: getMaxProjectionQuadrant(proj['8_week']),
    fourWeekMaxQ: getMaxProjectionQuadrant(proj['4_week']),
    projectionSeries: QUAD_IDS.map(q => {
      const bandText = PROJECTION_KEYS.map(key => {
        const band = formatProjectionBand(projBands[key]?.[`Q${q}`])
        const modal = projBands[key]?.p_most_likely?.[`Q${q}`]
        if (!band) return ''
        return `<br>${projBandsLevel}% band: ${band}` +
          (modal != null ? `<br>Most likely in ${(modal * 100).toFixed(0)}% of draws` : '')
      })
      return {
        x: PROJECTION_LABELS,
        y: PROJECTION_KEYS.map(key => (proj[key]?.[`Q${q}`] || 0) * 100),
        customdata: bandText,
        type: 'bar',
        name: QUAD_LABELS[q],
        marker: { color: QUAD_COLORS[q] },
        hovertemplate: `${QUAD_LABELS[q]}: %{y:.1f}%%{customdata}<extra></extra>`,
      }
    }),
  }), [proj, projBands, projBandsLevel])

  const mapFirstYear = dates.length ? String(dates[0]).slice(0, 4) : null
  const mapLastYear = dates.length ? String(dates[dates.length - 1]).slice(0, 4) : null
  const mapTitle = mapFirstYear
    ? `Market Price Map (Weekly, ${mapFirstYear}–${mapLastYear})`
    : 'Market Price Map'
  const agreement = safeData.fred_market_agreement
  const marketHistoryNote = safeData.classification_source === 'FRED'
    ? `The headline quadrant (Q${currentQuadrant} ${getQuadrantShortName(currentQuadrant)}) comes from FRED economic data. This map plots market prices instead — stock momentum (SPY + XLI, 13-week change) against the TIPS-to-Treasury ratio (TIP / IEF, 13-week change) — because that is the ${dates.length.toLocaleString()}-week history the Markov forecast is trained on. On this map the current state is Q${scatterMeta.marketCurrentQuadrant} ${getQuadrantShortName(scatterMeta.marketCurrentQuadrant)}.`
    : 'This map and the current classification both use market prices: stock momentum (SPY + XLI) against the TIPS-to-Treasury ratio (TIP / IEF).'
  const transitionEngineNote = statesAligned
    ? `Transition engine is anchored to Q${transitionAnchorQuadrant} ${getQuadrantShortName(transitionAnchorQuadrant)} using market-proxy history.`
    : `FRED classifies the current macro state as Q${currentQuadrant} ${getQuadrantShortName(currentQuadrant)}, while the transition engine is anchored to market-proxy Q${transitionAnchorQuadrant} ${getQuadrantShortName(transitionAnchorQuadrant)} for consistency with the Markov training data.`

  if (loading) return <p style={{ color: 'var(--accent-2)' }}>Loading quadrant analysis (fetching about 20 years of weekly data)...</p>
  if (error) return <p style={{ color: 'var(--neg-2)' }}>{error}</p>
  if (!data) return null

  return (
    <div>
      {safeData.fred_key_required && (
        <div style={{
          marginBottom: '1rem', padding: '0.75rem 0.9rem', borderRadius: 8,
          background: 'rgba(255, 202, 40, 0.08)', border: '1px solid var(--warning)',
          color: 'var(--text-muted)', fontSize: '0.84rem', lineHeight: 1.45,
        }}>
          <strong style={{ color: 'var(--text-strong)' }}>FRED economic indicators are unavailable.</strong>{' '}
          Add and validate your own FRED API key in{' '}
          <button type="button" onClick={() => navigate('/settings')} style={{ padding: 0, border: 0, background: 'none', color: 'var(--accent-bright)', cursor: 'pointer', font: 'inherit', textDecoration: 'underline' }}>
            Settings → FRED Economic Data
          </button>{' '}
          after getting one from{' '}
          <a href="https://fredaccount.stlouisfed.org/apikeys" target="_blank" rel="noreferrer">fredaccount.stlouisfed.org/apikeys</a>.
          The market-proxy portion remains available, but it does not include FRED indicators or FRED-based adjustments.
        </div>
      )}
      {/* Header: Current Quadrant */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '0.75rem', alignItems: 'center', marginBottom: '1.25rem' }}>
        <div style={{
          background: `linear-gradient(135deg, ${QUAD_COLORS[data.current_quadrant]}22, ${QUAD_COLORS[data.current_quadrant]}44)`,
          border: `2px solid ${QUAD_COLORS[data.current_quadrant]}`,
          borderRadius: 10, padding: '0.75rem 1.5rem', textAlign: 'center',
        }}>
          <div style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)', marginBottom: 4, textTransform: 'uppercase', letterSpacing: 1 }}>
            Current Quadrant <SourceTag kind={headlineSource} style={{ marginLeft: 6 }} />
          </div>
          <div style={{ fontSize: '1.4rem', fontWeight: 700, color: QUAD_COLORS[data.current_quadrant] }}>
            Q{data.current_quadrant} - {data.current_quadrant_name}
          </div>
        </div>
        <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8, padding: '0.75rem 1.25rem' }}>
          <div style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)', marginBottom: 4 }}>
            {statesAligned ? '' : 'Market '}Q{transitionAnchorQuadrant} {getQuadrantShortName(transitionAnchorQuadrant)} — Stay Next Week
            <SourceTag kind="market" style={{ marginLeft: 6 }} />
          </div>
          <div style={{ fontSize: '1.2rem', fontWeight: 700, color: data.confidence_pct >= 50 ? 'var(--p-4caf50)' : data.confidence_pct >= 30 ? 'var(--p-ff9800)' : 'var(--neg-2)' }}>
            {data.confidence_pct}%
          </div>
        </div>
        <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8, padding: '0.75rem 1.25rem' }}>
          <div style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)', marginBottom: 4 }}>
            Growth {data.classification_source === 'FRED' ? 'Z-Score' : 'Momentum'}
            <SourceTag kind={headlineSource} style={{ marginLeft: 6 }} />
          </div>
          <div style={{ fontSize: '1.1rem', fontWeight: 600, color: data.growth_score > 0 ? 'var(--p-4caf50)' : 'var(--neg-2)' }}>
            {data.growth_score > 0 ? 'Up' : 'Down'} {data.growth_score.toFixed(2)}{data.classification_source !== 'FRED' ? '%' : ''}
          </div>
        </div>
        <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8, padding: '0.75rem 1.25rem' }}>
          <div style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)', marginBottom: 4 }}>
            Inflation {data.classification_source === 'FRED' ? 'Z-Score' : 'Momentum'}
            <SourceTag kind={headlineSource} style={{ marginLeft: 6 }} />
          </div>
          <div style={{ fontSize: '1.1rem', fontWeight: 600, color: data.inflation_score > 0 ? 'var(--neg-2)' : 'var(--p-4caf50)' }}>
            {data.inflation_score > 0 ? 'Up' : 'Down'} {data.inflation_score.toFixed(2)}{data.classification_source !== 'FRED' ? '%' : ''}
          </div>
        </div>
        <div style={{ flex: 1, minWidth: 200, background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8, padding: '0.75rem 1.25rem' }}>
          <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{data.current_quadrant_description}</div>
        </div>
      </div>

      <div className="card" style={{ padding: '0.7rem 1rem', marginBottom: '1rem', background: 'var(--p-10192b)', border: '1px solid var(--p-1d3357)' }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '0.75rem' }}>
          <div>
            <div style={{ fontSize: '0.68rem', color: 'var(--text-dim-2)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 4 }}>
              Macro Classification <SourceTag kind={headlineSource} style={{ marginLeft: 6 }} />
            </div>
            <div style={{ fontSize: '0.9rem', color: 'var(--text-strong)', fontWeight: 600 }}>
              Q{currentQuadrant} {data.current_quadrant_name} via {data.classification_source}
            </div>
          </div>
          <div>
            <div style={{ fontSize: '0.68rem', color: 'var(--text-dim-2)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 4 }}>
              Transition Engine <SourceTag kind="market" style={{ marginLeft: 6 }} />
            </div>
            <div style={{ fontSize: '0.9rem', color: 'var(--text-strong)', fontWeight: 600 }}>
              Q{transitionAnchorQuadrant} {getQuadrantShortName(transitionAnchorQuadrant)} market anchor
            </div>
          </div>
          <div>
            <div style={{ fontSize: '0.68rem', color: 'var(--text-dim-2)', textTransform: 'uppercase', letterSpacing: 1, marginBottom: 4 }}>State Alignment</div>
            <div style={{ fontSize: '0.9rem', color: statesAligned ? 'var(--p-4caf50)' : 'var(--p-ff9800)', fontWeight: 600 }}>
              {statesAligned ? 'Aligned' : 'Mixed Signal'}
            </div>
          </div>
        </div>
      </div>

      <SignalStrengthCard signal={signal} agreement={agreement} />

      {/* How to read this page (collapsed by default) */}
      <details className="card" style={{ padding: '0.6rem 1rem', marginBottom: '1rem', borderLeft: '3px solid var(--accent-2)' }}>
        <summary style={{ cursor: 'pointer', color: 'var(--accent-2)', fontWeight: 600, fontSize: '0.85rem' }}>
          How to read this page — economic data vs. market prices, signal strength and when to act
        </summary>
        <div style={{ marginTop: '0.75rem', fontSize: '0.8rem', color: 'var(--text-muted)', lineHeight: 1.6 }}>
          <p style={{ margin: '0 0 0.6rem' }}>
            This page measures growth and inflation two ways, so it can land in two different quadrants.
            When they differ, <strong>State Alignment</strong> shows <strong>Mixed Signal</strong>. Every card and
            section on the page carries a tag saying which side it comes from:{' '}
            <SourceTag kind="econ" /> for the headline and <SourceTag kind="market" /> for the map and forecast.
          </p>
          {data.classification_source === 'FRED' ? (
            <div style={{ overflowX: 'auto', marginBottom: '0.6rem' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.78rem' }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid var(--grid-line)' }}>
                    <th style={{ textAlign: 'left', padding: '4px 8px', color: 'var(--text-dim-2)', fontWeight: 600 }}></th>
                    <th style={{ textAlign: 'left', padding: '4px 8px', color: 'var(--text-strong)', fontWeight: 600 }}>
                      <SourceTag kind="econ" style={{ marginRight: 6 }} />Headline
                    </th>
                    <th style={{ textAlign: 'left', padding: '4px 8px', color: 'var(--text-strong)', fontWeight: 600 }}>
                      <SourceTag kind="market" style={{ marginRight: 6 }} />Map &amp; forecast
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    ['Source', 'FRED economic data', 'Market prices'],
                    ['Growth', 'Payrolls, industrial production, housing starts, jobless claims, unemployment', 'Stock momentum (SPY + XLI, 13-week change)'],
                    ['Inflation', 'CPI and Core CPI', 'TIPS vs. Treasuries (TIP / IEF, 13-week change)'],
                    ['Units', 'Z-scores: how unusual the recent change is', '% change'],
                    ['Updated', 'Monthly, released with a lag', 'Weekly'],
                    ['Map', `Economic Data Map (monthly${fredMap ? `, ${fredMap.count.toLocaleString()} months` : ''})`, `Market Price Map (weekly${dates.length ? `, ${dates.length.toLocaleString()} weeks` : ''})`],
                    ['Used for', 'The headline quadrant', 'The forecast: learned from the Market Price Map’s weekly history'],
                    [
                      'Today',
                      `Q${currentQuadrant} ${getQuadrantShortName(currentQuadrant)} (growth ${Number(data.growth_score).toFixed(2)}, inflation ${Number(data.inflation_score).toFixed(2)})`,
                      `Q${transitionAnchorQuadrant} ${getQuadrantShortName(transitionAnchorQuadrant)} (stocks ${Number(data.market_growth_score ?? 0).toFixed(1)}%, TIP / IEF ${Number(data.market_inflation_score ?? 0).toFixed(1)}%)`,
                    ],
                  ].map(([label, headline, market]) => (
                    <tr key={label} style={{ borderBottom: '1px solid var(--grid-line)' }}>
                      <td style={{ padding: '4px 8px', color: 'var(--text-dim-2)', whiteSpace: 'nowrap' }}>{label}</td>
                      <td style={{ padding: '4px 8px' }}>{headline}</td>
                      <td style={{ padding: '4px 8px' }}>{market}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p style={{ margin: '0 0 0.6rem' }}>
              Without a FRED key, the headline and the forecast both use market prices, so they always agree.
            </p>
          )}
          <p style={{ margin: '0 0 0.6rem' }}>
            In plain terms, the headline describes what the economy <strong>has been doing</strong>; the market side
            shows what markets are <strong>pricing now</strong>. Markets usually move first, so a Mixed Signal often
            means markets are betting the economic data is about to turn.
          </p>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '0.5rem 1.5rem' }}>
            <div>
              <div style={{ color: 'var(--text-strong)', fontWeight: 600, marginBottom: 2 }}>
                <SourceTag kind="econ" style={{ marginRight: 6 }} />Headline
              </div>
              <ul style={{ margin: 0, paddingLeft: '1.1rem' }}>
                <li>Current Quadrant</li>
                <li>Growth and Inflation Z-Score cards</li>
                <li>Macro Classification</li>
                <li>FRED Economic Indicators section</li>
                <li>Economic Data Map</li>
                <li>The quadrant named on the Regime Change badge</li>
              </ul>
            </div>
            <div>
              <div style={{ color: 'var(--text-strong)', fontWeight: 600, marginBottom: 2 }}>
                <SourceTag kind="market" style={{ marginRight: 6 }} />Map &amp; forecast
              </div>
              <ul style={{ margin: 0, paddingLeft: '1.1rem' }}>
                <li>The &ldquo;Stay Next Week&rdquo; card (chance markets stay in their quadrant)</li>
                <li>Transition Engine</li>
                <li>Market Growth Trend, Market Inflation Trend and Primary Risk</li>
                <li>Market Price Map</li>
                <li>This Week&rsquo;s Outlook, Transition Matrix, Forward Projections and Markov Chain Transition</li>
                <li>Historical Regime Distribution and Model Accuracy</li>
              </ul>
            </div>
          </div>
          <p style={{ margin: '0.6rem 0 0' }}>
            The two sides get separate maps because their axes use different units (Z-scores vs. % changes): the
            Economic Data Map plots the headline, and the Market Price Map plots market prices.
            {agreement && (
              <> Since {agreement.since.slice(0, 4)} they have shown the same quadrant in {agreement.agree_pct}% of
              months, so a Mixed Signal is common, not unusual.</>
            )}
          </p>

          <div style={{ color: 'var(--text-strong)', fontWeight: 600, margin: '0.9rem 0 0.3rem' }}>Which map is more accurate?</div>
          <p style={{ margin: '0 0 0.4rem' }}>
            Neither, in general. They answer different questions:
          </p>
          <ul style={{ margin: '0 0 0.6rem', paddingLeft: '1.1rem' }}>
            <li><strong>Economic Data Map</strong> — better at describing the economy. It uses real output, jobs and
              price data, but that data comes out weeks after each month ends and is often revised. Use it to
              <em> confirm</em> a regime, not to spot one early.</li>
            <li><strong>Market Price Map</strong> — better as an early signal. Prices update weekly and usually move
              months before the economic data. It is noisier: sentiment, rate moves and sell-offs can push it into a
              quadrant the economy never reaches, and TIP / IEF is only a rough stand-in for inflation. The forecast
              is trained on this map.</li>
          </ul>
          <p style={{ margin: '0 0 0.6rem' }}>
            A simple rule: use the market map for <strong>timing</strong>, wait for the economic map to
            <strong> confirm</strong> before a big change, and be most confident when both agree and both are well
            away from the center.
          </p>

          <div style={{ color: 'var(--text-strong)', fontWeight: 600, margin: '0.9rem 0 0.3rem' }}>How strong is the signal?</div>
          <p style={{ margin: '0 0 0.4rem' }}>
            The <strong>Signal Strength</strong> card above and the badge on each map title rate today&rsquo;s reading
            on three things:
          </p>
          <ul style={{ margin: '0 0 0.6rem', paddingLeft: '1.1rem' }}>
            <li><strong>Distance from the borders</strong> — how far NOW sits from the nearest quadrant line, in
              Z-score units. The quadrant depends on both axes, so the axis closest to its line counts. Under 0.5 is
              <strong> weak</strong> (a small change could flip the quadrant), 0.5–1.0 <strong>moderate</strong>, and
              1.0 or more <strong>strong</strong>. Market readings are divided by their own typical weekly spread so
              both maps use the same yardstick.</li>
            <li><strong>Held its quadrant</strong> — whether NOW and the last two monthly readings (economic map) or
              the last four weeks (market map) were all in the same quadrant. A reading that just arrived is less
              reliable than one that has stayed.</li>
            <li><strong>Agreement</strong> — whether the two maps show the same quadrant.</li>
          </ul>

          <div style={{ color: 'var(--text-strong)', fontWeight: 600, margin: '0.9rem 0 0.3rem' }}>When to act</div>
          <div style={{ overflowX: 'auto', marginBottom: '0.6rem' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.78rem' }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--grid-line)' }}>
                  <th style={{ textAlign: 'left', padding: '4px 8px', color: 'var(--text-dim-2)', fontWeight: 600 }}>Signal</th>
                  <th style={{ textAlign: 'left', padding: '4px 8px', color: 'var(--text-dim-2)', fontWeight: 600 }}>When</th>
                  <th style={{ textAlign: 'left', padding: '4px 8px', color: 'var(--text-dim-2)', fontWeight: 600 }}>What it suggests</th>
                </tr>
              </thead>
              <tbody>
                {[
                  ['strong', 'Strong', 'Maps agree, both at least moderate, both held their quadrant', 'Tilting toward the quadrant is reasonable. Do it in steps over a few weeks.'],
                  ['moderate', 'Moderate', 'Maps agree, but one reading is weak or has only just arrived', 'Small tilts at most; add only if the next update confirms.'],
                  ['turn', 'Possible turn', 'Market map clear and steady in another quadrant, economic map near a border', 'Watch. Act only if the next one or two economic updates move the same way.'],
                  ['conflict', 'Conflicting', 'Both maps clear of their borders but in different quadrants', 'Hold. No reliable direction until one side changes.'],
                  ['weak', 'Weak', 'Readings near the borders, or the maps disagree', 'Hold. The quadrant could change on the next update.'],
                ].map(([key, label, when, what]) => (
                  <tr key={key} style={{ borderBottom: '1px solid var(--grid-line)' }}>
                    <td style={{ padding: '4px 8px', color: VERDICT_STYLE[key].color, fontWeight: 600, whiteSpace: 'nowrap' }}>{label}</td>
                    <td style={{ padding: '4px 8px' }}>{when}</td>
                    <td style={{ padding: '4px 8px' }}>{what}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p style={{ margin: '0 0 0.4rem' }}>
            <strong>Reading the trail:</strong> the white line on the Economic Data Map is the last 12 months. A trail
            that stays in one corner and moves away from the center is a firm regime. A trail that zig-zags across the
            lines near the center means the economy is between regimes. NOW uses each indicator&rsquo;s latest reading,
            so its last step can be bigger than the others.
          </p>
          <p style={{ margin: 0 }}>
            Quadrant calls are about tilts, not all-in moves. Use <strong>Run backtest</strong> below to see how each
            map&rsquo;s quadrant lined up with later asset returns over any period. This is an educational guide, not
            investment advice.
          </p>
        </div>
      </details>

      {/* FRED Economic Indicators */}
      {fredDisplay && (() => {
        return (
          <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
              <h3 style={{ color: 'var(--accent-2)', margin: 0, fontSize: '1rem' }}>
                FRED Economic Indicators (Z-Scores) <SourceTag kind="econ" style={{ marginLeft: 8 }} />
              </h3>
              <span style={{ fontSize: '0.7rem', color: 'var(--p-666)', background: 'var(--p-0e1525)', padding: '2px 8px', borderRadius: 4 }}>
                Source: {data.classification_source || 'FRED'} | {entries.length} indicators via FRED API
              </span>
            </div>
            <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', marginBottom: '0.6rem', padding: '0.4rem 0.6rem', background: 'var(--p-0e1525)', borderRadius: 6, fontSize: '0.65rem', color: 'var(--text-dim-2)', alignItems: 'center' }}>
              <span style={{ fontWeight: 600, color: 'var(--text-strong)' }}>Z-Score Guide:</span>
              <span>A Z-score measures how far a value is from its historical average in standard deviations.</span>
              <span style={{ color: 'var(--p-4caf50)' }}>* Normal (&lt;1.0)</span>
              <span style={{ color: 'var(--p-ff9800)' }}>* Elevated (1.0-2.0)</span>
              <span style={{ color: 'var(--neg-2)' }}>* Extreme (&gt;2.0)</span>
              <span style={{ color: 'var(--text-dim-2)' }}>| + positive = above avg | - negative = below avg | Growth and inflation score their recent change from zero, so + means accelerating and - means decelerating</span>
            </div>
            {categories.map(cat => {
              const catEntries = entries.filter(([, v]) => v.category === cat.key)
              if (catEntries.length === 0) return null
              return (
                <div key={cat.key} style={{ marginBottom: '0.75rem' }}>
                  <div style={{ fontSize: '0.7rem', color: cat.color, fontWeight: 600, textTransform: 'uppercase', letterSpacing: 1, marginBottom: '0.35rem', borderBottom: `1px solid ${cat.color}33`, paddingBottom: 3 }}>
                    {cat.label}
                  </div>
                  <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                    {catEntries.map(([name, info]) => {
                      const extColor = info.extremity === 'Extreme' ? '#ef5350' : info.extremity === 'Elevated' ? '#ff9800' : '#4caf50'
                      const zChg = info.z_change || 0
                      const zArrow = zChg > 0.01 ? '^' : zChg < -0.01 ? 'v' : '->'
                      const zChgColor = zChg > 0.01 ? '#4caf50' : zChg < -0.01 ? '#ef5350' : '#666'
                      return (
                        <div key={name} style={{
                          flex: '1 1 210px', background: 'var(--p-0e1525)', borderRadius: 8, padding: '0.55rem 0.75rem',
                          border: `1px solid ${extColor}33`,
                        }}>
                          <div style={{ fontSize: '0.72rem', color: 'var(--text-dim-2)', marginBottom: 3 }}>{name}</div>
                          <div style={{ display: 'flex', alignItems: 'baseline', gap: '0.4rem', flexWrap: 'wrap' }}>
                            {info.previous_value != null && (
                              <span style={{ fontSize: '0.72rem', color: 'var(--p-666)', textDecoration: 'line-through' }}>
                                {info.previous_value}
                              </span>
                            )}
                            {info.previous_value != null && (
                              <span style={{ fontSize: '0.72rem', color: 'var(--p-666)' }}>-&gt;</span>
                            )}
                            <span style={{ fontSize: '1rem', fontWeight: 700, color: 'var(--text-strong)' }}>
                              {info.current_value}
                            </span>
                            <span style={{
                              fontSize: '0.72rem', fontWeight: 600, padding: '1px 5px', borderRadius: 4,
                              background: `${extColor}22`, color: extColor,
                            }}>
                              Z: {info.z_score?.toFixed(2)}
                            </span>
                          </div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '0.3rem', fontSize: '0.65rem', color: 'var(--p-666)', marginTop: 2 }}>
                            <span>{info.direction} | {info.extremity}</span>
                            {info.previous_z != null && (
                              <span style={{ color: zChgColor, fontWeight: 600 }}>
                                {zArrow} {Math.abs(zChg).toFixed(2)}
                              </span>
                            )}
                            <span>| {info.latest_date}</span>
                          </div>
                        </div>
                      )
                    })}
                  </div>
                </div>
              )
            })}
            {/* Composite Z-scores */}
            <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginTop: '0.5rem', borderTop: '1px solid var(--grid-line)', paddingTop: '0.5rem' }}>
              {data.fred_growth_z != null && (
                <div style={{
                  flex: '1 1 200px', background: 'var(--p-0e1525)', borderRadius: 8, padding: '0.55rem 0.75rem',
                  border: '1px solid #4caf5033',
                }}>
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-dim-2)', marginBottom: 3 }}>Composite Growth Momentum Z</div>
                  <div style={{ fontSize: '1.1rem', fontWeight: 700, color: data.fred_growth_z > 0 ? 'var(--p-4caf50)' : 'var(--neg-2)' }}>
                    {data.fred_growth_z.toFixed(2)}
                  </div>
                  <div style={{ fontSize: '0.65rem', color: 'var(--p-666)', marginTop: 2 }}>
                    Average of {growthCount} growth momentum indicators
                  </div>
                </div>
              )}
              {data.fred_inflation_z != null && (
                <div style={{
                  flex: '1 1 200px', background: 'var(--p-0e1525)', borderRadius: 8, padding: '0.55rem 0.75rem',
                  border: '1px solid #ff980033',
                }}>
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-dim-2)', marginBottom: 3 }}>Composite Inflation Momentum Z</div>
                  <div style={{ fontSize: '1.1rem', fontWeight: 700, color: data.fred_inflation_z > 0 ? 'var(--neg-2)' : 'var(--p-4caf50)' }}>
                    {data.fred_inflation_z.toFixed(2)}
                  </div>
                  <div style={{ fontSize: '0.65rem', color: 'var(--p-666)', marginTop: 2 }}>
                    Average of {inflationCount} inflation momentum indicators
                  </div>
                </div>
              )}
              {data.fred_inflation_leading_z != null && (
                <div style={{
                  flex: '1 1 200px', background: 'var(--p-0e1525)', borderRadius: 8, padding: '0.55rem 0.75rem',
                  border: '1px solid #ffb74d33',
                }}>
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-dim-2)', marginBottom: 3 }}>Leading Inflation Signals Z</div>
                  <div style={{ fontSize: '1.1rem', fontWeight: 700, color: data.fred_inflation_leading_z > 0 ? 'var(--neg-2)' : 'var(--p-4caf50)' }}>
                    {data.fred_inflation_leading_z.toFixed(2)}
                  </div>
                  <div style={{ fontSize: '0.65rem', color: 'var(--p-666)', marginTop: 2 }}>
                    Average of {leadingCount} market signals · forecast only
                  </div>
                </div>
              )}
            </div>
          </div>
        )
      })()}

      {/* Interpretation & Likely Direction */}
      {data.interpretation && (() => {
        const interp = data.interpretation
        const flagColors = { GREEN: '#4caf50', YELLOW: '#ff9800', RED: '#ef5350' }
        const flagBg = { GREEN: 'rgba(76,175,80,0.12)', YELLOW: 'rgba(255,152,0,0.12)', RED: 'rgba(239,83,80,0.12)' }
        const flagLevel = { GREEN: 'Regime Stable', YELLOW: 'Regime Change Possible', RED: 'Regime Change Imminent' }
        // Name the headline regime: that is the one the page is about.
        const flagQuad = currentQuadrant
        // The badge already states the level, so drop the matching lead-in sentence.
        const flagDetail = (interp.regime_flag_text || '')
          .replace(/^(Regime Change (POSSIBLE|IMMINENT)|Regime is STABLE)\.\s*/, '')
        return (
          <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem', borderLeft: `4px solid ${flagColors[interp.regime_flag]}` }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '0.75rem' }}>
              <div style={{
                background: flagBg[interp.regime_flag], border: `1px solid ${flagColors[interp.regime_flag]}`,
                borderRadius: 6, padding: '0.4rem 0.75rem', fontWeight: 700,
                color: flagColors[interp.regime_flag], fontSize: '0.85rem',
              }}>
                {flagLevel[interp.regime_flag] || interp.regime_flag} · Q{flagQuad} {getQuadrantShortName(flagQuad)}
              </div>
              <span style={{ color: 'var(--text-muted)', fontSize: '0.82rem' }}>
                {!statesAligned && (
                  <span style={{ color: 'var(--text-dim-2)' }}>
                    Markets are pricing Q{transitionAnchorQuadrant} {getQuadrantShortName(transitionAnchorQuadrant)}, so the forecast starts there.{' '}
                  </span>
                )}
                {flagDetail}
              </span>
            </div>

            <div style={{ display: 'flex', gap: '1rem', marginBottom: '0.75rem', flexWrap: 'wrap', alignItems: 'center' }}>
              <SourceTag kind="market" />
              <div style={{ background: 'var(--p-0e1525)', borderRadius: 6, padding: '0.5rem 0.75rem', fontSize: '0.8rem' }}>
                <span style={{ color: 'var(--text-dim-2)' }}>Market Growth Trend: </span>
                <span style={{ color: interp.growth_trend === 'accelerating' ? 'var(--p-4caf50)' : interp.growth_trend === 'decelerating' ? 'var(--neg-2)' : 'var(--p-ff9800)', fontWeight: 600 }}>
                  {interp.growth_trend.charAt(0).toUpperCase() + interp.growth_trend.slice(1)}
                </span>
                <span style={{ color: 'var(--p-666)', marginLeft: 6 }}>({interp.growth_delta_4w >= 0 ? '+' : ''}{interp.growth_delta_4w.toFixed(2)}% / 4wk)</span>
              </div>
              <div style={{ background: 'var(--p-0e1525)', borderRadius: 6, padding: '0.5rem 0.75rem', fontSize: '0.8rem' }}>
                <span style={{ color: 'var(--text-dim-2)' }}>Market Inflation Trend: </span>
                <span style={{ color: interp.inflation_trend === 'accelerating' ? 'var(--neg-2)' : interp.inflation_trend === 'decelerating' ? 'var(--p-4caf50)' : 'var(--p-ff9800)', fontWeight: 600 }}>
                  {interp.inflation_trend.charAt(0).toUpperCase() + interp.inflation_trend.slice(1)}
                </span>
                <span style={{ color: 'var(--p-666)', marginLeft: 6 }}>({interp.inflation_delta_4w >= 0 ? '+' : ''}{interp.inflation_delta_4w.toFixed(2)}% / 4wk)</span>
              </div>
              <div style={{ background: 'var(--p-0e1525)', borderRadius: 6, padding: '0.5rem 0.75rem', fontSize: '0.8rem' }}>
                <span style={{ color: 'var(--text-dim-2)' }}>Primary Risk from Q{transitionAnchorQuadrant}: </span>
                <span style={{ color: QUAD_COLORS[interp.primary_risk_quad], fontWeight: 600 }}>
                  Q{interp.primary_risk_quad} {interp.primary_risk_name} ({interp.primary_risk_pct}%)
                </span>
              </div>
            </div>

            <div style={{ marginTop: '0.5rem' }}>
              <div style={{ fontSize: '0.8rem', fontWeight: 600, color: 'var(--accent-2)', marginBottom: '0.35rem' }}>Likely Direction of Change</div>
              <p style={{ color: 'var(--p-cfd8dc)', fontSize: '0.85rem', lineHeight: 1.6, margin: 0 }}>
                {interp.direction_narrative}
              </p>
            </div>
          </div>
        )
      })()}

      {/* Economic-data (FRED) quadrant map */}
      {fredMap && (
        <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem' }}>
          <h3 style={{ color: 'var(--accent-2)', margin: '0 0 0.5rem', fontSize: '1rem' }}>
            Economic Data Map (Monthly, {fredMap.firstYear}–{fredMap.lastYear}) <SourceTag kind="econ" style={{ marginLeft: 8 }} /> <StrengthBadge side={signal.econ} style={{ marginLeft: 6 }} />
          </h3>
          <p style={{ color: 'var(--text-dim)', fontSize: '0.75rem', margin: '0 0 0.75rem' }}>
            The headline&rsquo;s growth and inflation composites (the same FRED scores as the top cards), one point
            per month for {fredMap.count.toLocaleString()} months. The line traces the last 12 months into{' '}
            <strong>NOW</strong>, today&rsquo;s headline (Q{fredMap.nowQuadrant} {getQuadrantShortName(fredMap.nowQuadrant)}),
            which uses each indicator&rsquo;s latest reading even when they come from different months.
            {agreement && (
              <> Since {agreement.since.slice(0, 4)}, this map and the Market Price Map below were in the same quadrant
              in <strong>{agreement.agree_pct}%</strong> of {agreement.months} months (random chance would be about 25%).</>
            )}
          </p>
          <Plot
            data={fredMap.traces}
            layout={{
              template: 'plotly_dark',
              paper_bgcolor: 'transparent', plot_bgcolor: '#0e1525',
              margin: { l: 60, r: 30, t: 10, b: 50 },
              height: 420,
              xaxis: { title: 'Growth Momentum (Z-score, FRED)', zeroline: true, zerolinecolor: '#556', zerolinewidth: 2, gridcolor: '#1a2233', range: [fredMap.gMin, fredMap.gMax] },
              yaxis: { title: 'Inflation Momentum (Z-score, FRED)', zeroline: true, zerolinecolor: '#556', zerolinewidth: 2, gridcolor: '#1a2233', range: [fredMap.iMin, fredMap.iMax] },
              shapes: [
                { type: 'rect', x0: 0, x1: fredMap.gMax + 10, y0: fredMap.iMin - 10, y1: 0, fillcolor: QUAD_BG[1], line: { width: 0 }, layer: 'below' },
                { type: 'rect', x0: 0, x1: fredMap.gMax + 10, y0: 0, y1: fredMap.iMax + 10, fillcolor: QUAD_BG[2], line: { width: 0 }, layer: 'below' },
                { type: 'rect', x0: fredMap.gMin - 10, x1: 0, y0: 0, y1: fredMap.iMax + 10, fillcolor: QUAD_BG[3], line: { width: 0 }, layer: 'below' },
                { type: 'rect', x0: fredMap.gMin - 10, x1: 0, y0: fredMap.iMin - 10, y1: 0, fillcolor: QUAD_BG[4], line: { width: 0 }, layer: 'below' },
              ],
              annotations: fredMap.annotations,
              showlegend: false,
            }}
            config={RESPONSIVE_PLOT_CONFIG}
            style={{ width: '100%', height: 420 }}
          />
        </div>
      )}

      {/* Market-price quadrant map (the Markov forecast's training history) */}
      <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem' }}>
        <h3 style={{ color: 'var(--accent-2)', margin: '0 0 0.5rem', fontSize: '1rem' }}>
          {mapTitle} <SourceTag kind="market" style={{ marginLeft: 8 }} /> <StrengthBadge side={signal.market} style={{ marginLeft: 6 }} />
        </h3>
        <p style={{ color: 'var(--text-dim)', fontSize: '0.75rem', margin: '0 0 0.75rem' }}>
          {marketHistoryNote}
        </p>
        <Plot
          data={scatterMeta.traces}
          layout={{
            template: 'plotly_dark',
            paper_bgcolor: 'transparent', plot_bgcolor: '#0e1525',
            margin: { l: 60, r: 30, t: 10, b: 50 },
            height: 420,
            xaxis: { title: 'Market Proxy Growth Momentum (%)', zeroline: true, zerolinecolor: '#556', zerolinewidth: 2, gridcolor: '#1a2233', range: [scatterMeta.gMin, scatterMeta.gMax] },
            yaxis: { title: 'Market Proxy Inflation Momentum (%)', zeroline: true, zerolinecolor: '#556', zerolinewidth: 2, gridcolor: '#1a2233', range: [scatterMeta.iMin, scatterMeta.iMax] },
            shapes: [
              { type: 'rect', x0: 0, x1: scatterMeta.gMax + 10, y0: scatterMeta.iMin - 10, y1: 0, fillcolor: QUAD_BG[1], line: { width: 0 }, layer: 'below' },
              { type: 'rect', x0: 0, x1: scatterMeta.gMax + 10, y0: 0, y1: scatterMeta.iMax + 10, fillcolor: QUAD_BG[2], line: { width: 0 }, layer: 'below' },
              { type: 'rect', x0: scatterMeta.gMin - 10, x1: 0, y0: 0, y1: scatterMeta.iMax + 10, fillcolor: QUAD_BG[3], line: { width: 0 }, layer: 'below' },
              { type: 'rect', x0: scatterMeta.gMin - 10, x1: 0, y0: scatterMeta.iMin - 10, y1: 0, fillcolor: QUAD_BG[4], line: { width: 0 }, layer: 'below' },
            ],
            annotations: scatterMeta.annotations,
            showlegend: false,
          }}
          config={RESPONSIVE_PLOT_CONFIG}
          style={{ width: '100%', height: 420 }}
        />
      </div>

      <RegimeBacktestPanel pf={pf} />

      {/* This Week's Outlook - current-week-specific probabilities */}
      <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem' }}>
        <h3 style={{ color: 'var(--accent-2)', margin: '0 0 0.5rem', fontSize: '1rem' }}>
          This Week's Outlook - Next Week Probabilities <SourceTag kind="market" style={{ marginLeft: 8 }} />
        </h3>
        <p style={{ color: 'var(--text-dim)', fontSize: '0.75rem', marginBottom: '0.75rem' }}>
          {transitionEngineNote}
        </p>
        <p style={{ color: 'var(--text-dim)', fontSize: '0.75rem', marginBottom: '0.75rem' }}>
          Adjusted for current momentum, FRED Z-scores, and conditional matching
          {data.conditional_observations != null && ` (${data.conditional_observations} similar historical weeks, weight ${(safeData.conditional_weight || 0).toFixed(2)})`}
        </p>
        <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
          {adjustedTransitionCards.map(({ q, adjustedProb: adjProb, historicalProb: histProb, delta, isSelf, isMax }) => {
            return (
              <div key={q} style={{
                flex: '1 1 180px', padding: '0.75rem 1rem', borderRadius: 8,
                background: isMax ? `${QUAD_COLORS[q]}20` : 'var(--p-0e1525)',
                border: isMax ? `2px solid ${QUAD_COLORS[q]}` : '1px solid var(--grid-line)',
                textAlign: 'center', position: 'relative',
              }}>
                {isSelf && (
                  <div style={{ position: 'absolute', top: 4, right: 8, fontSize: '0.6rem', color: 'var(--text-dim-2)', textTransform: 'uppercase', letterSpacing: 1 }}>
                    Stay
                  </div>
                )}
                <div style={{ fontSize: '0.8rem', color: QUAD_COLORS[q], fontWeight: 600, marginBottom: 4 }}>
                  {isSelf ? `Stay Q${q}` : `-> Q${q}`} {QUAD_LABELS[q]?.split(' ').slice(1).join(' ')}
                </div>
                <div style={{ fontSize: '1.8rem', fontWeight: 700, color: isMax ? 'var(--white)' : 'var(--text-muted)' }}>
                  {adjProb.toFixed(1)}%
                </div>
                 <div style={{ fontSize: '0.75rem', color: 'var(--text-dim-2)', marginTop: 4 }}>
                   Baseline: {histProb.toFixed(1)}%
                 </div>
                {Math.abs(delta) >= 0.1 && (
                  <div style={{
                    fontSize: '0.75rem', fontWeight: 600, marginTop: 2,
                    color: delta > 0 ? (isSelf ? 'var(--p-4caf50)' : 'var(--p-ff9800)') : (isSelf ? 'var(--neg-2)' : 'var(--p-4caf50)'),
                  }}>
                    {delta > 0 ? '^' : 'v'} {Math.abs(delta).toFixed(1)}pp
                  </div>
                )}
                {/* Mini bar */}
                <div style={{ marginTop: 6, height: 6, background: 'var(--surface)', borderRadius: 3, overflow: 'hidden' }}>
                  <div style={{
                    width: `${adjProb}%`, height: '100%', background: QUAD_COLORS[q],
                    borderRadius: 3, opacity: 0.8,
                  }} />
                </div>
              </div>
            )
          })}
        </div>
      </div>

      {/* Transition Matrix Heatmap + Forward Projections side by side */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '1rem', marginBottom: '1rem' }}>
        {/* Transition Matrix (Historical Baseline) */}
        <div className="card" style={{ padding: '0.75rem 1rem' }}>
          <h3 style={{ color: 'var(--accent-2)', margin: '0 0 0.5rem', fontSize: '1rem' }}>
            Historical Transition Matrix (Weekly Probabilities) <SourceTag kind="market" style={{ marginLeft: 8 }} />
          </h3>
          <p style={{ color: 'var(--text-dim)', fontSize: '0.75rem', marginBottom: '0.5rem' }}>
            Based on {data.total_observations} weekly observations - {'>'} indicates the transition anchor state
          </p>
          <Plot
            data={[{
              z: stm.map(row => row.map(v => v * 100)),
              x: quadLabels,
              y: quadLabels.map((l, i) => i === transitionAnchorQuadrant - 1 ? `> ${l}` : l),
              type: 'heatmap',
              colorscale: [[0, '#0e1525'], [0.5, '#1a5276'], [1, '#4caf50']],
              xgap: 3, ygap: 3,
              hovertemplate: '%{z:.1f}%<extra></extra>',
              showscale: false,
            }]}
            layout={{
              template: 'plotly_dark',
              paper_bgcolor: 'transparent', plot_bgcolor: '#0e1525',
              margin: { l: 120, r: 20, t: 10, b: 80 },
              height: 340,
              xaxis: { title: 'To', side: 'bottom', tickangle: -30 },
              yaxis: { title: 'From', autorange: 'reversed' },
              annotations: heatmapAnnotations,
            }}
            config={RESPONSIVE_PLOT_CONFIG}
            style={{ width: '100%', height: 340 }}
          />
        </div>

        {/* Forward Projections */}
        <div className="card" style={{ padding: '0.75rem 1rem' }}>
          <h3 style={{ color: 'var(--accent-2)', margin: '0 0 0.5rem', fontSize: '1rem' }}>
            Forward Projections (from Q{transitionAnchorQuadrant}) <SourceTag kind="market" style={{ marginLeft: 8 }} />
          </h3>
          {/* 2-Month Forecast Hero */}
          {proj['8_week'] && (
            <div style={{ marginBottom: '0.75rem' }}>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', fontWeight: 600, marginBottom: '0.4rem', textTransform: 'uppercase', letterSpacing: 1 }}>
                2-Month Forecast (8 Weeks)
              </div>
              <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                {QUAD_IDS.map(q => {
                  const pct8 = ((proj['8_week']?.[`Q${q}`] || 0) * 100)
                  const pct1 = ((proj['1_week']?.[`Q${q}`] || 0) * 100)
                  const delta = pct8 - pct1
                  const isMax = q === projectionDisplay.eightWeekMaxQ
                  return (
                    <div key={q} style={{
                      flex: 1, minWidth: 140, padding: '0.6rem 0.75rem', borderRadius: 8,
                      background: isMax ? `${QUAD_COLORS[q]}30` : 'var(--p-0e1525)',
                      border: isMax ? `2px solid ${QUAD_COLORS[q]}` : '1px solid var(--grid-line)',
                      textAlign: 'center',
                    }}>
                      <div style={{ fontSize: '0.72rem', color: QUAD_COLORS[q], fontWeight: 600, marginBottom: 4 }}>
                        Q{q} {getQuadrantShortName(q)}
                      </div>
                      <div style={{ fontSize: '1.5rem', fontWeight: 700, color: isMax ? 'var(--white)' : 'var(--text-dim-2)' }}>
                        {pct8.toFixed(0)}%
                      </div>
                      {formatProjectionBand(projBands['8_week']?.[`Q${q}`]) && (
                        <div
                          style={{ fontSize: '0.68rem', color: 'var(--text-muted)' }}
                          title={`${projBandsLevel}% credible band from the uncertainty in the historical transition matrix`}
                        >
                          ({formatProjectionBand(projBands['8_week']?.[`Q${q}`])})
                        </div>
                      )}
                      <div style={{ fontSize: '0.65rem', color: delta > 0.5 ? 'var(--p-ff9800)' : delta < -0.5 ? 'var(--p-4caf50)' : 'var(--p-666)', marginTop: 2 }}>
                        {delta > 0.5 ? `^ ${delta.toFixed(1)}pp from 1wk` : delta < -0.5 ? `v ${Math.abs(delta).toFixed(1)}pp from 1wk` : `-> stable vs 1wk`}
                      </div>
                    </div>
                  )
                })}
              </div>
              {(() => {
                const maxQ = projectionDisplay.eightWeekMaxQ
                const maxPct = ((proj['8_week']?.[`Q${maxQ}`] || 0) * 100).toFixed(0)
                const stagPct = ((proj['8_week']?.Q3 || 0) * 100).toFixed(0)
                const maxBand = formatProjectionBand(projBands['8_week']?.[`Q${maxQ}`])
                const maxModal = projBands['8_week']?.p_most_likely?.[`Q${maxQ}`]
                return (
                  <div style={{ marginTop: '0.5rem', fontSize: '0.75rem', color: 'var(--text-muted)', background: 'var(--p-0e1525)', padding: '0.4rem 0.75rem', borderRadius: 6 }}>
                    Most likely regime in 2 months: <strong style={{ color: QUAD_COLORS[maxQ] }}>Q{maxQ} {getQuadrantShortName(maxQ)}</strong> at {maxPct}%
                    {maxBand && <span> ({maxBand})</span>}
                    {maxModal != null && <span>, most likely in {(maxModal * 100).toFixed(0)}% of draws</span>}
                    {maxQ !== 3 && Number(stagPct) >= 20 && (
                      <span> | <span style={{ color: 'var(--neg-2)' }}>Stagflation risk: {stagPct}%</span></span>
                    )}
                  </div>
                )
              })()}
            </div>
          )}
          {/* 4-Week Outlook Summary */}
          {proj['4_week'] && (
            <div style={{ marginBottom: '0.75rem' }}>
              <div style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)', fontWeight: 600, marginBottom: '0.3rem', textTransform: 'uppercase', letterSpacing: 1 }}>
                1-Month Outlook (4 Weeks)
              </div>
              <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                {QUAD_IDS.map(q => {
                  const pct = ((proj['4_week']?.[`Q${q}`] || 0) * 100).toFixed(0)
                  const isMax = q === projectionDisplay.fourWeekMaxQ
                  return (
                    <div key={q} style={{
                      flex: 1, minWidth: 90, padding: '0.4rem 0.5rem', borderRadius: 6,
                      background: isMax ? `${QUAD_COLORS[q]}30` : 'var(--p-0e1525)',
                      border: isMax ? `2px solid ${QUAD_COLORS[q]}` : '1px solid var(--grid-line)',
                      textAlign: 'center',
                    }}>
                      <div style={{ fontSize: '0.7rem', color: QUAD_COLORS[q], fontWeight: 600, marginBottom: 2 }}>
                        Q{q} {getQuadrantShortName(q)}
                      </div>
                      <div style={{ fontSize: '1.1rem', fontWeight: 700, color: isMax ? 'var(--white)' : 'var(--text-dim-2)' }}>
                        {pct}%
                      </div>
                      {formatProjectionBand(projBands['4_week']?.[`Q${q}`]) && (
                        <div
                          style={{ fontSize: '0.65rem', color: 'var(--text-muted)' }}
                          title={`${projBandsLevel}% credible band from the uncertainty in the historical transition matrix`}
                        >
                          ({formatProjectionBand(projBands['4_week']?.[`Q${q}`])})
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            </div>
          )}
          <Plot
            data={projectionDisplay.projectionSeries}
            layout={{
              template: 'plotly_dark',
              paper_bgcolor: 'transparent', plot_bgcolor: '#0e1525',
              margin: { l: 50, r: 20, t: 10, b: 50 },
              height: 340,
              barmode: 'stack',
              yaxis: { title: 'Probability (%)', range: [0, 100], gridcolor: '#1a2233' },
              xaxis: { gridcolor: '#1a2233' },
              legend: { orientation: 'h', yanchor: 'bottom', y: 1.02, xanchor: 'center', x: 0.5, font: { size: 11 } },
            }}
            config={RESPONSIVE_PLOT_CONFIG}
            style={{ width: '100%', height: 340 }}
          />
          {projBands['4_week'] && (
            <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
              Ranges in parentheses are {projBandsLevel}% credible bands: how far each probability could move given
              how little independent history the transition matrix rests on. Hover a bar for the band at every horizon.
            </div>
          )}
        </div>
      </div>

      {/* Current Transition Probabilities + Asset Tilts */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '1rem', marginBottom: '1rem' }}>
        {/* Where We're Headed */}
        <div className="card" style={{ padding: '0.75rem 1rem' }}>
          <h3 style={{ color: 'var(--accent-2)', margin: '0 0 0.75rem', fontSize: '1rem' }}>
            Markov Chain Transition (from Q{transitionAnchorQuadrant} {transitionAnchorName}) <SourceTag kind="market" style={{ marginLeft: 8 }} />
          </h3>
          {QUAD_IDS.map(q => {
            const prob = (tm[transitionAnchorQuadrant - 1]?.[q - 1] || 0) * 100
            const count = tc[transitionAnchorQuadrant - 1]?.[q - 1] || 0
            const isMax = prob === maxAdjustedTransitionProb
            const isSelf = q === transitionAnchorQuadrant
            return (
              <div key={q} style={{
                display: 'flex', alignItems: 'center', gap: '0.75rem',
                padding: '0.5rem 0.75rem', marginBottom: '0.35rem',
                background: isSelf ? `${QUAD_COLORS[q]}18` : 'transparent',
                borderLeft: `4px solid ${QUAD_COLORS[q]}`,
                borderRadius: 4,
              }}>
                <div style={{ width: 140, fontWeight: 600, color: QUAD_COLORS[q], fontSize: '0.85rem' }}>
                  {isSelf ? `Stay in Q${q}` : `-> Q${q} ${QUAD_LABELS[q].split(' ').slice(1).join(' ')}`}
                </div>
                <div style={{ flex: 1 }}>
                  <div style={{ background: 'var(--p-0e1525)', borderRadius: 4, height: 20, position: 'relative', overflow: 'hidden' }}>
                    <div style={{
                      width: `${prob}%`, height: '100%', background: QUAD_COLORS[q],
                      opacity: 0.7, borderRadius: 4, transition: 'width 0.3s',
                    }} />
                  </div>
                </div>
                <div style={{ width: 60, textAlign: 'right', fontWeight: 700, color: isMax && !isSelf ? 'var(--p-ff9800)' : 'var(--text)', fontSize: '0.95rem' }}>
                  {prob.toFixed(1)}%
                </div>
                <div style={{ width: 50, textAlign: 'right', color: 'var(--p-666)', fontSize: '0.75rem' }}>
                  ({count})
                </div>
                {isMax && !isSelf && prob > 25 && (
                  <span style={{ fontSize: '0.7rem', background: '#ff980033', color: 'var(--p-ff9800)', padding: '2px 6px', borderRadius: 4 }}>
                    Primary Risk
                  </span>
                )}
              </div>
            )
          })}
        </div>

        {/* Asset Class Tilts - All Quadrants */}
        <div className="card" style={{ padding: '0.75rem 1rem' }}>
          <h3 style={{ color: 'var(--accent-2)', margin: '0 0 0.75rem', fontSize: '1rem' }}>
            Asset Class Performance by Quadrant
            {assetStats && <SourceTag kind="market" style={{ marginLeft: 8 }} />}
          </h3>
          {assetStats ? (
            <MeasuredAssetTable stats={assetStats} tilts={data.all_asset_tilts} currentQuadrant={currentQuadrant} />
          ) : (
          <>
          {assetStatsState === 'loading' && (
            <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', marginBottom: '0.4rem' }}>
              Loading measured returns… showing the rule-of-thumb ratings meanwhile.
            </div>
          )}
          {assetStatsState === 'error' && (
            <div style={{ fontSize: '0.7rem', color: 'var(--text-muted)', marginBottom: '0.4rem' }}>
              Measured returns couldn't load (price data unavailable); showing the rule-of-thumb ratings.
            </div>
          )}
          <table style={{ width: '100%', fontSize: '0.82rem', borderCollapse: 'collapse' }}>
            <thead>
              <tr style={{ borderBottom: '1px solid var(--grid-line)' }}>
                <th style={{ ...thStyle, textAlign: 'left' }}>Asset Class</th>
                {[1, 2, 3, 4].map(q => (
                  <th key={q} style={{
                    ...thStyle, textAlign: 'center',
                    color: q === currentQuadrant ? QUAD_COLORS[q] : 'var(--text-dim-2)',
                    fontWeight: q === currentQuadrant ? 700 : 600,
                  }}>
                    Q{q}{q === data.current_quadrant ? ' *' : ''}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.keys(data.all_asset_tilts?.[1] || {}).map(asset => (
                <tr key={asset} style={{ borderBottom: '1px solid var(--p-0a1628)' }}>
                  <td style={{ ...tdStyle, fontWeight: 600 }}>{asset}</td>
                  {[1, 2, 3, 4].map(q => {
                    const rating = data.all_asset_tilts?.[q]?.[asset] || '--'
                    const isCurrentQ = q === currentQuadrant
                    return (
                      <td key={q} style={{
                        ...tdStyle, textAlign: 'center',
                        color: TILT_COLORS[rating] || 'var(--text-dim-2)',
                        fontWeight: isCurrentQ ? 700 : 400,
                        background: isCurrentQ ? `${QUAD_COLORS[q]}10` : 'transparent',
                      }}>
                        {fitReading(rating)}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
          </>
          )}
        </div>
      </div>

      {/* Regime Distribution */}
      <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem' }}>
        <h3 style={{ color: 'var(--accent-2)', margin: '0 0 0.5rem', fontSize: '1rem' }}>
          Historical Regime Distribution <SourceTag kind="market" style={{ marginLeft: 8 }} />
        </h3>
        <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap' }}>
          {QUAD_IDS.map(q => {
            const d = data.regime_distribution?.[`Q${q}`] || {}
            const lr = data.long_run?.[`Q${q}`]
            return (
              <div key={q} style={{
                flex: 1, minWidth: 150, background: `${QUAD_COLORS[q]}12`,
                border: `1px solid ${QUAD_COLORS[q]}44`, borderRadius: 8, padding: '0.75rem',
                textAlign: 'center',
              }}>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-dim-2)', marginBottom: 4 }}>{QUAD_LABELS[q]}</div>
                <div style={{ fontSize: '1.3rem', fontWeight: 700, color: QUAD_COLORS[q] }}>{d.pct || 0}%</div>
                <div style={{ fontSize: '0.75rem', color: 'var(--p-666)' }}>{d.count || 0} weeks</div>
                {lr && (
                  <div style={{ marginTop: 6, paddingTop: 6, borderTop: `1px solid ${QUAD_COLORS[q]}33`, fontSize: '0.7rem', color: 'var(--text-muted)', lineHeight: 1.6 }}>
                    <div title="Share of weeks this quadrant settles at in the long run under the historical transition matrix, with its 95% band">
                      Long run: <strong style={{ color: 'var(--text-dim-2)' }}>{(lr.share.mean * 100).toFixed(0)}%</strong>
                      {' '}({(lr.share.lo * 100).toFixed(0)}–{(lr.share.hi * 100).toFixed(0)}%)
                    </div>
                    <div title="Typical number of weeks a stay in this quadrant lasts, from its weekly stay probability, with its 95% band">
                      Typical stay: <strong style={{ color: 'var(--text-dim-2)' }}>{lr.dwell_weeks.median.toFixed(1)} wks</strong>
                      {' '}({lr.dwell_weeks.lo.toFixed(1)}–{lr.dwell_weeks.hi.toFixed(1)})
                    </div>
                    {lr.observed_spells?.count > 0 && (
                      <div title="Completed stays in the weekly history (the current, unfinished stay is left out)">
                        Seen: {lr.observed_spells.count} stays, avg {lr.observed_spells.mean_weeks} wks
                      </div>
                    )}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </div>

      {/* Brier Score - Model Accuracy Tracker */}
      <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem' }}>
        <h3 style={{ color: 'var(--accent-2)', margin: '0 0 0.5rem', fontSize: '1rem' }}>
          Model Accuracy - Brier Score <SourceTag kind="market" style={{ marginLeft: 8 }} />
        </h3>
        <div style={{ fontSize: '0.75rem', color: 'var(--text-dim-2)', marginBottom: '0.75rem', lineHeight: 1.5, background: 'var(--p-0e1525)', padding: '0.5rem 0.75rem', borderRadius: 6 }}>
          <p style={{ margin: '0 0 0.4rem' }}>
            The <strong style={{ color: 'var(--text-strong)' }}>Brier Score</strong> measures how accurate the model's probability forecasts are over time.
            Each week, the model predicts the probability of landing in each of the 4 quadrants. When the target date arrives,
            we compare the prediction to what actually happened.
          </p>
          <p style={{ margin: '0 0 0.4rem' }}>
            <strong style={{ color: 'var(--text-strong)' }}>How it works:</strong> For each prediction, we compute (predicted probability - actual outcome)^2
            across all 4 quadrants, then average over all predictions. A perfect forecast scores <strong style={{ color: 'var(--p-4caf50)' }}>0.0</strong>,
            and a completely wrong forecast scores close to <strong style={{ color: 'var(--neg-2)' }}>2.0</strong>.
          </p>
          <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap', marginTop: '0.3rem' }}>
            <span><span style={{ color: 'var(--p-4caf50)', fontWeight: 600 }}>* Excellent (&lt;0.10)</span> - Very well calibrated</span>
            <span><span style={{ color: 'var(--pos-muted)', fontWeight: 600 }}>* Good (&lt;0.25)</span> - Useful predictions</span>
            <span><span style={{ color: 'var(--p-ff9800)', fontWeight: 600 }}>* Fair (&lt;0.50)</span> - Some predictive value</span>
            <span><span style={{ color: 'var(--neg-2)', fontWeight: 600 }}>* Poor (&gt;=0.50)</span> - No better than random</span>
          </div>
        </div>
        {data.brier_scores ? (
          <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
            {BRIER_HORIZONS.map(({ key, label }) => {
              const bs = data.brier_scores[key]
              if (!bs) return (
                <div key={key} style={{
                  flex: 1, minWidth: 180, background: 'var(--p-0e1525)', borderRadius: 8,
                  padding: '0.75rem', border: '1px solid var(--grid-line)', textAlign: 'center',
                }}>
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-dim-2)', marginBottom: 4 }}>{label}</div>
                  <div style={{ fontSize: '1rem', color: 'var(--p-666)' }}>Collecting data...</div>
                  <div style={{ fontSize: '0.65rem', color: 'var(--p-555)', marginTop: 4 }}>Needs {'>='}2 resolved predictions</div>
                </div>
              )
              const scoreColor = bs.rating === 'Excellent' ? '#4caf50' : bs.rating === 'Good' ? '#66bb6a' : bs.rating === 'Fair' ? '#ff9800' : '#ef5350'
              return (
                <div key={key} style={{
                  flex: 1, minWidth: 180, background: 'var(--p-0e1525)', borderRadius: 8,
                  padding: '0.75rem', border: `1px solid ${scoreColor}44`, textAlign: 'center',
                }}>
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-dim-2)', marginBottom: 4 }}>{label}</div>
                  <div style={{ fontSize: '1.5rem', fontWeight: 700, color: scoreColor }}>{bs.score.toFixed(3)}</div>
                  <div style={{ fontSize: '0.72rem', color: scoreColor, fontWeight: 600, marginTop: 2 }}>{bs.rating}</div>
                  <div style={{ fontSize: '0.65rem', color: 'var(--p-666)', marginTop: 4 }}>{bs.n_predictions} predictions scored</div>
                </div>
              )
            })}
          </div>
        ) : (
          <div style={{ textAlign: 'center', padding: '1rem', color: 'var(--p-666)' }}>
            <div style={{ fontSize: '1rem', marginBottom: '0.3rem' }}>Tracking started - collecting predictions</div>
            <div style={{ fontSize: '0.75rem' }}>
              Brier scores will appear once enough time has passed for predictions to be verified against actual outcomes.
              The 1-week score will populate first (after ~2 weeks), followed by 1-month and 2-month scores.
            </div>
          </div>
        )}
        {data.band_checks && <BandCheckPanel checks={data.band_checks} />}
      </div>
    </div>
  )
}

// ─── Main Component ───────────────────────────────────────────────────────────

// The tabs in three groups: reading the macro regime, the market's internals,
// and how it all bears on your own holdings.
const TAB_GROUPS = [
  { label: 'Market read', tabs: [
    { id: 'conditions', label: 'Macro Conditions' },
    { id: 'quadrants', label: 'Regime Quadrants' },
    { id: 'consensus', label: 'Risk Consensus' },
    { id: 'pulse', label: 'Macro Pulse' },
    { id: 'overlay', label: 'Trend Overlay' },
    { id: 'orca', label: 'Orca' },
  ] },
  { label: 'Market internals', tabs: [
    { id: 'vix', label: 'VIX' },
    { id: 'positioning', label: 'Options Positioning' },
    { id: 'breadth', label: 'Breadth' },
    { id: 'liquidity', label: 'Liquidity' },
    { id: 'fear-greed', label: 'Fear & Greed' },
  ] },
  { label: 'Your portfolio', tabs: [
    { id: 'exposure', label: 'Portfolio Exposure' },
    { id: 'tilts', label: 'Rebalancing Tilts' },
    { id: 'income', label: 'Income Benchmark' },
    { id: 'classifications', label: 'Classifications' },
    { id: 'fundamentals', label: 'Fundamentals' },
  ] },
]
const TAB_IDS = new Set(TAB_GROUPS.flatMap(g => g.tabs.map(t => t.id)))
const LAST_TAB_KEY = 'macro_lastTab'

export default function MacroRegimeDashboard() {
  const pf = useProfileFetch()
  const { selection } = useProfile()
  // The open tab lives in the address (?tab=breadth) so it survives a reload and
  // can be bookmarked; with none there, the tab used last opens.
  const [searchParams, setSearchParams] = useSearchParams()
  const urlTab = searchParams.get('tab')
  const activeTab = TAB_IDS.has(urlTab) ? urlTab
    : (TAB_IDS.has(localStorage.getItem(LAST_TAB_KEY)) ? localStorage.getItem(LAST_TAB_KEY) : 'conditions')
  useEffect(() => { localStorage.setItem(LAST_TAB_KEY, activeTab) }, [activeTab])
  const setActiveTab = useCallback((id) => {
    // A new tab drops the old tab's own parameters (Breadth's open fund).
    setSearchParams({ tab: id }, { replace: true })
  }, [setSearchParams])

  return (
    <div className="page">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12, flexWrap: 'wrap' }}>
        <div>
          <div style={{ fontSize: '0.8rem' }}><NavLink to="/">← Dashboard</NavLink></div>
          <h1 style={{ margin: '0.2rem 0 0.3rem' }}>Macro Regime Dashboard</h1>
        </div>
        <DataHealthButton pf={pf} />
      </div>
      <p style={{ color: 'var(--text-dim)', fontSize: '0.85rem', marginBottom: '1rem' }}>
        Current macro conditions, portfolio exposure analysis, and illustrative rule-based allocation comparisons.
      </p>
      <NotFinancialAdviceNotice />
      <p style={{ color: 'var(--text-dim)', fontSize: '0.75rem', margin: '0 0 1rem' }}>
        This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.{' '}
        <a href="https://fred.stlouisfed.org/docs/api/terms_of_use.html" target="_blank" rel="noreferrer">FRED API Terms of Use</a>
      </p>

      <MacroVerdictStrip pf={pf} activeTab={activeTab} onOpen={setActiveTab} refreshKey={activeTab} />

      <div className="tabs macro-regime-tabs macro-tab-groups">
        {TAB_GROUPS.map(g => (
          <div key={g.label} className="macro-tab-group" role="group" aria-label={g.label}>
            <span className="macro-tab-group-label">{g.label}</span>
            <div className="macro-tab-group-tabs">
              {g.tabs.map(t => (
                <button key={t.id} className={`tab ${activeTab === t.id ? 'active' : ''}`} onClick={() => setActiveTab(t.id)}>
                  {t.label}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>

      {activeTab === 'conditions' && <ConditionsTab pf={pf} key={selection?.id || 'cond'} />}
      {activeTab === 'exposure' && <ExposureTab pf={pf} key={selection?.id || 'exp'} />}
      {activeTab === 'tilts' && <TiltsTab pf={pf} key={selection?.id || 'tilts'} />}
      {activeTab === 'income' && <IncomeBenchmarkTab pf={pf} key={selection?.id || 'income'} />}
      {activeTab === 'classifications' && <ClassificationsTab pf={pf} key={selection?.id || 'class'} />}
      {activeTab === 'quadrants' && <QuadrantTab pf={pf} key={selection?.id || 'quad'} />}
      {activeTab === 'consensus' && <RiskConsensusTab pf={pf} key={selection?.id || 'consensus'} />}
      {activeTab === 'pulse' && <MacroPulseTab pf={pf} key={selection?.id || 'pulse'} />}
      {activeTab === 'overlay' && <TrendOverlayTab pf={pf} />}
      {activeTab === 'orca' && <OrcaTab />}
      {activeTab === 'vix' && <VixTab pf={pf} />}
      {activeTab === 'positioning' && <OptionsPositioningTab pf={pf} />}
      {activeTab === 'breadth' && <BreadthTab pf={pf} />}
      {activeTab === 'liquidity' && <LiquidityTab pf={pf} />}
      {activeTab === 'fear-greed' && <FearGreedTab pf={pf} />}
      {activeTab === 'fundamentals' && <FundamentalsTab pf={pf} />}
    </div>
  )
}

