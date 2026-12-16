import { useState } from 'react'
import ThemedPlot from './ThemedPlot'
import { formatMacroDate } from '../utils/macroHistory'

const TEAL = '#168a79'
const BLUE = '#4f86e8'
const PURPLE = '#9568d4'
const ORANGE = '#d77c21'
const RED = '#da5c69'
const GOLD = '#ac911a'
const GRAY = '#8194a9'

const CHARTS = {
  gdp: {
    title: 'Real GDP growth and its drivers',
    note: 'Bars show BEA contributions to quarterly growth at an annual rate. The dashed line shows the Atlanta Fed GDPNow model estimate for each quarter.',
    axis: '% / percentage points',
    sources: [
      ['DPCERY2Q224SBEA', 'Consumer spending', TEAL, 'bar'],
      ['A008RY2Q224SBEA', 'Business investment', BLUE, 'bar'],
      ['A011RY2Q224SBEA', 'Housing investment', PURPLE, 'bar'],
      ['A014RY2Q224SBEA', 'Inventories', ORANGE, 'bar'],
      ['A019RY2Q224SBEA', 'Net exports', RED, 'bar'],
      ['A822RY2Q224SBEA', 'Government', GOLD, 'bar'],
      ['A191RL1Q225SBEA', 'Real GDP growth', GRAY],
      ['GDPNOW', 'GDPNow estimate', BLUE, 'dash'],
    ],
  },
  households: {
    title: 'Household spending and income',
    note: 'Spending and after-tax income are adjusted for inflation. The saving rate shows the share of disposable income saved.',
    axis: 'Year-over-year growth',
    lowerAxis: 'Saving rate (%)',
    sources: [
      ['PCEC96', 'Real spending', TEAL],
      ['DSPIC96', 'Real after-tax income', BLUE],
      ['PSAVERT', 'Saving rate', PURPLE, 'lower'],
    ],
  },
  labor: {
    title: 'Payrolls and jobless claims',
    note: 'Payroll bars show net jobs added each month. Initial claims count new applications for benefits. Continuing claims count people still receiving benefits.',
    axis: 'Jobs added (thousands)',
    lowerAxis: 'Claims (thousands)',
    sources: [
      ['PAYEMS', 'Monthly payroll change', BLUE, 'bar'],
      ['PAYEMS', '3-month average', ORANGE, 'average'],
      ['ICSA', 'Initial claims', GRAY, 'lower'],
      ['IC4WSA', 'Initial claims, 4-week average', TEAL, 'lower'],
      ['CCSA', 'Continuing claims', PURPLE, 'lower'],
    ],
  },
  housing: {
    title: 'Housing activity and mortgage rates',
    note: 'Permits and starts are reported at seasonally adjusted annual rates. Mortgage rates are weekly averages.',
    axis: 'Units (thousands, annualized)',
    lowerAxis: 'Mortgage rate (%)',
    sources: [
      ['PERMIT', 'Building permits', BLUE],
      ['HOUST', 'Housing starts', TEAL],
      ['MORTGAGE30US', '30-year mortgage rate', ORANGE, 'lower'],
    ],
  },
  'inflation-drivers': {
    title: 'Inflation by category',
    note: 'Each line shows price growth for a category. The component growth rates do not add up to headline CPI.',
    axis: 'Price growth (%)',
    sources: [
      ['CPIAUCSL', 'Headline CPI', GRAY],
      ['CUSR0000SAH1', 'Shelter', BLUE],
      ['CPIUFDSL', 'Food', TEAL],
      ['CPIENGSL', 'Energy', ORANGE],
      ['CUSR0000SA0L12E', 'All other items', PURPLE],
    ],
  },
  'bank-credit': {
    title: 'Bank lending and credit card delinquencies',
    note: 'Lending standards are for commercial and industrial loans to large and midsize firms. Positive values mean more banks tightened than eased.',
    axis: 'Net tightening (%)',
    lowerAxis: 'Delinquency rate (%)',
    sources: [
      ['DRTSCILM', 'Banks tightening standards', BLUE],
      ['DRCCLACBS', 'Credit card delinquency rate', ORANGE, 'lower'],
    ],
  },
}

function SeriesUpdates({ series, chart }) {
  const latest = series.find(source => source.id === 'GDPNOW')?.points.at(-1)
  const matching = new Map(series.map(source => [source.id, source]))
  const updates = chart.sources
    .filter(([sid, , , style]) => style !== 'average' && matching.get(sid)?.updated)
  return (
    <>
      {latest && (
        <p className="mh-nowcast">
          <strong>GDPNow {latest[1].toFixed(2)}%</strong> annualized · Q{Math.ceil(Number(latest[0].slice(5, 7)) / 3)} {latest[0].slice(0, 4)}
        </p>
      )}
      {updates.length > 0 && (
        <p className="mh-dim mh-chart-note">
          {updates.map(([sid, name]) => `${name} updated ${formatMacroDate(matching.get(sid).updated)}`).join(' · ')}
        </p>
      )}
    </>
  )
}

export default function MacroComparisonChart({ id, series = [], recessions = [], range }) {
  const chart = CHARTS[id]
  const [short, setShort] = useState(false)
  const sources = new Map(series.map(source => [source.id, source]))
  const quarterly = id === 'gdp' || id === 'bank-credit'
  const data = chart.sources.flatMap(([sid, name, color, style]) => {
    const source = sources.get(sid)
    const points = style === 'average' ? source?.average_points : short ? source?.short_points : source?.points
    if (!points?.length) return []
    const visible = range ? points.filter(([date]) => date >= range[0] && date <= range[1]) : points
    if (!visible.length) return []
    const unit = style === 'bar' && id === 'gdp' ? ' pp' : id === 'labor' || (id === 'housing' && style !== 'lower') ? 'k' : '%'
    const trace = {
      name, x: visible.map(([date]) => date), y: visible.map(([, value]) => value),
      yaxis: style === 'lower' ? 'y2' : 'y',
      hovertemplate: `%{y:,.2f}${unit}<extra>${name}</extra>`,
    }
    return style === 'bar'
      ? [{ ...trace, type: 'bar', marker: { color }, ...(quarterly && { width: 55 * 86400000 }) }]
      : [{
          ...trace, type: 'scatter', mode: visible.length === 1 || style === 'dash' ? 'lines+markers' : 'lines',
          marker: { size: 5 }, line: { color, width: 1.8, dash: style === 'dash' ? 'dash' : 'solid' },
        }]
  })
  const shapes = range ? recessions
    .filter(([start, end]) => end > range[0] && start < range[1])
    .map(([start, end]) => ({
      type: 'rect', xref: 'x', yref: 'paper', y0: 0, y1: 1,
      x0: start < range[0] ? range[0] : start, x1: end > range[1] ? range[1] : end,
      fillcolor: 'rgba(123, 140, 156, 0.17)', line: { width: 0 }, layer: 'below',
    })) : []
  const height = chart.lowerAxis ? 420 : 330

  return (
    <div id={`macro-${id}`} className="card mh-card mh-comparison" tabIndex={-1}>
      <div className="mh-card-head">
        <h4>{chart.title}</h4>
        {id === 'inflation-drivers' && (
          <div className="mh-frames mh-comparison-frames" role="group" aria-label="Inflation calculation">
            <button className={`mh-frame${!short ? ' active' : ''}`} type="button" aria-pressed={!short} onClick={() => setShort(false)}>Year over year</button>
            <button className={`mh-frame${short ? ' active' : ''}`} type="button" aria-pressed={short} onClick={() => setShort(true)}>3 months annualized</button>
          </div>
        )}
      </div>
      <SeriesUpdates series={series} chart={chart} />
      {series.some(source => source.stale) && <p className="mh-dim mh-chart-note">Some series are showing a saved copy.</p>}
      {data.length > 0 ? (
        <ThemedPlot
          themeSurface
          data={data}
          layout={{
            height, autosize: true, margin: { t: 12, r: 18, b: 78, l: 78 },
            barmode: 'relative', hovermode: 'x unified', hoversubplots: 'axis',
            legend: { orientation: 'h', y: -0.18 },
            uirevision: `${id}-${range?.join('-')}-${short}`,
            xaxis: {
              type: 'date', anchor: chart.lowerAxis ? 'y2' : 'y',
              range: range || undefined, hoverformat: quarterly ? 'Q%q %Y' : '%b %d, %Y',
            },
            yaxis: {
              title: { text: chart.axis, font: { size: 11 } },
              domain: chart.lowerAxis ? [0.57, 1] : [0, 1],
            },
            ...(chart.lowerAxis && { yaxis2: { title: { text: chart.lowerAxis, font: { size: 11 } }, domain: [0, 0.42] } }),
            shapes,
          }}
          config={{ displayModeBar: false, responsive: true, doubleClick: 'reset' }}
          useResizeHandler
          style={{ width: '100%', minHeight: height }}
        />
      ) : <div className="mh-chart-empty">No observations available in this date range.</div>}
      <p className="mh-dim mh-chart-note">{chart.note}{shapes.length > 0 && ' Shading marks U.S. recessions.'}</p>
    </div>
  )
}
