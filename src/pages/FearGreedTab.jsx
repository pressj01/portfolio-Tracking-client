import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import Plot from '../components/ThemedPlot'
import { useTheme } from '../context/ThemeContext'
import './FearGreedTab.css'

const BANDS = [
  [0, 25, 'Extreme Fear'], [25, 45, 'Fear'], [45, 55, 'Neutral'],
  [55, 75, 'Greed'], [75, 100, 'Extreme Greed'],
]
const COMPARISONS = [
  ['previous_close', 'Previous close'], ['previous_1_week', '1 week ago'],
  ['previous_1_month', '1 month ago'], ['previous_1_year', '1 year ago'],
]
const INDICATORS = [
  {
    key: 'momentum', title: 'Market momentum', series: 'S&P 500', average: '125-day moving average',
    text: 'The 125-day average puts the current S&P 500 level in context. A climb above the average signals stronger momentum. A drop below it points to weakening demand for stocks.',
  },
  {
    key: 'strength', title: 'Stock price strength', series: 'Net new 52-week highs on the NYSE', unit: '%',
    text: 'This compares stocks reaching new annual highs with those falling to new lows. A negative reading means new lows outnumber highs, even if a few large stocks are lifting the overall market.',
  },
  {
    key: 'breadth', title: 'Stock price breadth', series: 'McClellan Volume Summation Index',
    text: 'Breadth tracks trading volume in rising and falling NYSE stocks. A rising line suggests buyers are driving more of the activity. A falling line suggests selling pressure is building.',
  },
  {
    key: 'options', title: 'Put and call options', series: '5-day average put/call ratio', digits: 3,
    text: 'Puts can protect against falling prices. When put volume rises relative to call volume, the ratio climbs, often reflecting greater demand for protection.',
  },
  {
    key: 'volatility', title: 'Market volatility', series: 'VIX', average: '50-day moving average',
    text: 'The VIX measures how much movement options traders expect in the S&P 500 over the next 30 days. A spike above its recent average can signal more uncertainty.',
  },
  {
    key: 'safe_haven', title: 'Safe haven demand', series: '20-day stock return minus bond return', unit: ' pp',
    text: 'A negative gap means Treasury bonds have outperformed stocks over the last 20 trading days. A widening lead for bonds can reflect a shift toward safety.',
  },
  {
    key: 'junk_bonds', title: 'Junk bond demand', series: 'High-yield minus investment-grade bond yields', unit: ' pp',
    text: 'The spread measures the extra yield investors demand to hold lower-rated bonds. A wider gap indicates greater caution about credit risk. A narrower gap suggests more appetite for risk.',
  },
]

const dateFormat = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/New_York', month: 'short', day: 'numeric', year: 'numeric',
  hour: 'numeric', minute: '2-digit', second: '2-digit', timeZoneName: 'short',
})

function Updated({ timestamp }) {
  return timestamp && <time dateTime={timestamp}>Updated {dateFormat.format(new Date(timestamp))}</time>
}

// The source displays whole points by dropping the fractional part. Keep
// the original precision for the needle, the line and the hover values.
function Gauge({ score, rating }) {
  const point = (value, r) => {
    const a = value * Math.PI / 100
    return [310 - r * Math.cos(a), 304 - r * Math.sin(a)]
  }
  return (
    <svg className="fg-gauge" viewBox="0 0 620 340" role="img"
      aria-label={`Fear & Greed Index: ${Math.floor(score)} out of 100, ${rating}`} textAnchor="middle">
      {BANDS.map(([start, end, label]) => {
        const a = start === 0 ? 0 : start + 0.28
        const b = end === 100 ? 100 : end - 0.28
        const mid = (a + b) / 2
        const words = label.toUpperCase().split(' ')
        return (
          <g key={label} data-rating={label} className={rating === label ? 'fg-band active' : 'fg-band'}>
            <path d={`M${point(a, 296)} A296 296 0 0 1 ${point(b, 296)} L${point(b, 190)} A190 190 0 0 0 ${point(a, 190)} Z`} />
            <text transform={`translate(${point(mid, 252)}) rotate(${mid * 1.8 - 90})`}>
              {words.map((word, i) => <tspan key={word} x="0" y={words.length === 1 ? 6 : i * 20 - 4}>{word}</tspan>)}
            </text>
          </g>
        )
      })}
      {Array.from({ length: 41 }, (_, i) => {
        const value = i * 2.5
        const [x, y] = point(value, 173)
        return <circle key={i} cx={x} cy={y} r={i % 10 === 0 ? 3 : 1.7} fill="var(--text-dim)" />
      })}
      {[0, 25, 50, 75, 100].map(value => {
        // Keep the scale marks fixed. Shift a label just enough to clear the needle.
        const offset = Math.max(0, 4 - Math.abs(score - value))
        const direction = value === 0 || (value !== 100 && score <= value) ? 1 : -1
        const [x, y] = point(value + direction * offset, 148)
        return <text key={value} x={x} y={y + 6} fontSize="18" fill="var(--text-dim)">{value}</text>
      })}
      <path d="M0 -8 L-220 -2 Q-225 0 -220 2 L0 8 Z" fill="var(--text-strong)"
        transform={`translate(310 304) rotate(${score * 1.8})`} />
      <circle cx="310" cy="304" r="66" fill="var(--surface)" />
      <text x="310" y="297" fontSize="46" fontWeight="800" fill="var(--text-strong)">{Math.floor(score)}</text>
      <text x="310" y="325" fontSize="20" fontWeight="700" data-rating={rating} fill="var(--fg-tone)">{rating}</text>
    </svg>
  )
}

function Overview({ data }) {
  return (
    <div className="fg-overview">
      <Gauge score={data.score} rating={data.rating} />
      <dl className="fg-comparisons">
        {COMPARISONS.map(([key, label]) => {
          const reading = data.comparisons[key]
          return (
            <div key={key}>
              <dt>{label}</dt>
              <dd data-rating={reading?.rating}>
                {reading ? <>
                  <strong>{reading.rating}</strong>
                  <span className="fg-leader" />
                  <span className="fg-score">{Math.floor(reading.score)}</span>
                </> : 'Unavailable'}
              </dd>
            </div>
          )
        })}
      </dl>
    </div>
  )
}

function HistoryChart({ item, history, average, timeline = false }) {
  const { isDark } = useTheme()
  const { series, unit = '', digits = 2 } = item
  if (!history.values.length) return <p className="fg-empty">No history available for {series}.</p>
  const lines = [{ name: series, data: history, color: isDark ? '#70bfff' : '#1768a5' }]
  if (average?.values.length) lines.push({ name: item.average, data: average, color: isDark ? '#ffb354' : '#d96400' })
  const height = timeline ? 330 : 230
  return (
    <div className="fg-chart">
      {!timeline && (
        <div className="fg-legend">
          {lines.map(({ name, data, color }) => (
            <span key={name}>
              <i style={{ background: color }} />{name}{' '}
              <strong>{data.values.at(-1).toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })}{unit}</strong>
            </span>
          ))}
          {item.average && lines.length === 1 && <span>{item.average} unavailable</span>}
        </div>
      )}
      <Plot
        themeSurface
        data={lines.map(({ name, data, color }) => ({
          type: 'scatter', name, x: data.dates, y: data.values,
          mode: data.dates.length === 1 ? 'markers' : 'lines', line: { color, width: 2 },
          hovertemplate: `${name}  <b>%{y:,.${digits}f}${unit}</b><extra></extra>`,
        }))}
        layout={{
          height, autosize: true, showlegend: false, hovermode: 'x unified', dragmode: false,
          margin: { t: 10, b: 36, l: 8, r: timeline ? 40 : 66 },
          xaxis: {
            type: 'date', dtick: 'M3', tickformat: '%b\n%Y', hoverformat: '%b %d, %Y',
            fixedrange: true, automargin: true, ticklabelstandoff: 5,
          },
          yaxis: {
            side: 'right', fixedrange: true, automargin: true, griddash: 'dot', ticksuffix: unit, ticklabelstandoff: 6,
            tickformat: timeline ? 'd' : ',~f', nticks: 6,
            ...(timeline && { range: [0, 100], dtick: 25, tickmode: 'linear' }),
          },
          shapes: timeline ? [25, 75].map(y => ({
            type: 'rect', xref: 'paper', x0: 0, x1: 1, y0: y, y1: y === 25 ? 0 : 100,
            fillcolor: y === 25 ? 'rgba(232,69,82,0.06)' : 'rgba(31,177,118,0.07)',
            line: { width: 0 }, layer: 'below',
          })) : [],
          annotations: timeline ? [25, 75].map(y => ({
            xref: 'paper', x: 0.01, xanchor: 'left', y, yanchor: y === 25 ? 'top' : 'bottom',
            text: y === 25 ? '↓ Extreme Fear' : '↑ Extreme Greed', showarrow: false, borderpad: 4,
          })) : [],
        }}
        config={{ responsive: true, displayModeBar: false, displaylogo: false }}
        style={{ width: '100%', height }} useResizeHandler
      />
    </div>
  )
}

function Indicator({ item, indicator }) {
  const { reading, updated_at, history, average } = indicator
  return (
    <article className="fg-indicator">
      <div className="fg-line">
        <h3>{item.title}</h3>
        {reading && <span className="fg-rating" data-rating={reading.rating}>{reading.rating}</span>}
      </div>
      <div className="fg-detail">
        <HistoryChart item={item} history={history} average={average} />
        <div className="fg-explanation">
          <p>{item.text}</p>
          <Updated timestamp={updated_at} />
        </div>
      </div>
    </article>
  )
}

export default function FearGreedTab({ pf }) {
  const [params, setParams] = useSearchParams()
  const view = params.get('view') === 'timeline' ? 'Timeline' : 'Overview'
  function setView(name) {
    const next = new URLSearchParams(params)
    next.set('tab', 'fear-greed')
    if (name === 'Timeline') next.set('view', 'timeline')
    else next.delete('view')
    setParams(next, { replace: true })
  }
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  const [refresh, setRefresh] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    pf('/api/macro/fear-greed', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ force: refresh > 0 }), signal: controller.signal,
    }).then(async response => {
      const result = await response.json().catch(() => null)
      if (controller.signal.aborted) return
      if (!response.ok || !result || result.error) {
        setError(response.status === 404 ? 'Restart the backend to load the new Fear & Greed tab.'
          : result?.error || 'Could not load the index.')
        return
      }
      setData(result)
      setError(result.stale ? 'CNN could not be reached. Showing the last successful reading.' : null)
    }).catch(() => {
      if (!controller.signal.aborted) setError('Could not load the index. Check your connection and try again.')
    }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [pf, refresh])

  function reload() {
    setLoading(true)
    setError(null)
    setRefresh(n => n + 1)
  }

  return (
    <section className="fg-tab" aria-label="Fear & Greed Index">
      <div className="fg-panel">
        <header className="fg-line">
          <div>
            <h2>Fear &amp; Greed Index</h2>
            <div className="fg-source">
              <a href="https://www.cnn.com/markets/fear-and-greed" target="_blank" rel="noreferrer">CNN Business ↗</a>
              <Updated timestamp={data?.updated_at} />
              <Link to="/help?topic=fear-greed">How to read this index</Link>
            </div>
          </div>
          <div className="fg-controls">
            <div role="group" aria-label="Index view">
              {['Overview', 'Timeline'].map(name =>
                <button key={name} aria-pressed={view === name} onClick={() => setView(name)}>{name}</button>
              )}
            </div>
            <button className="btn btn-secondary" onClick={reload} disabled={loading}>
              {loading && data ? 'Refreshing…' : error ? 'Retry' : 'Refresh'}
            </button>
          </div>
        </header>
        {error && <p role="alert">{error}</p>}
        {loading && !data && <p className="fg-empty" role="status">Loading the index and seven indicators…</p>}
        {data && (view === 'Overview' ? <Overview data={data} /> :
          <div className="fg-timeline">
            <div className="fg-line">
              <h3>Index history · 1 year</h3>
              <strong data-rating={data.rating}>{Math.floor(data.score)} · {data.rating}</strong>
            </div>
            <HistoryChart timeline item={{ series: 'Fear & Greed Index' }} history={data.history} />
          </div>
        )}
      </div>
      {data && (
        <section className="fg-panel">
          <h2>7 Fear &amp; Greed indicators</h2>
          {INDICATORS.map(item => <Indicator key={item.key} item={item} indicator={data.indicators[item.key]} />)}
        </section>
      )}
    </section>
  )
}
