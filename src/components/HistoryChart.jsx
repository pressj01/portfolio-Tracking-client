// Shared by the long-history pages (Macro History, Commodities): a line chart
// of a monthly series with its 10, 20 and 50-year average lines, and the
// time-frame buttons that pick how much of it to show.
import { useMemo } from 'react'
import ThemedPlot from './ThemedPlot'
import { MACRO_TIME_FRAMES, pointsInTimeFrame } from '../utils/macroHistory'

const LINE_COLOR = '#2ec4a6'
const FILL_COLOR = 'rgba(46,196,166,0.10)'
const PLOT_CONFIG = { displayModeBar: false, responsive: true, doubleClick: 'reset' }
const CHART_HEIGHT = 230

export const AVERAGE_LINES = [
  { years: '10', label: '10-yr avg', color: '#5b8def' },
  { years: '20', label: '20-yr avg', color: '#b388ff' },
  { years: '50', label: '50-yr avg', color: '#ffa726' },
]

// ``points`` are ``[[iso date, value], ...]``; ``axis`` is Plotly y-axis
// formatting and ``hover`` the value part of the hover text, e.g. '%{y:.2f}%'.
// ``zeroLine`` draws a red line at 0 (for spreads, where below 0 means inverted).
export function HistoryChart({ chartKey, points: allPoints, averages, frameId, axis, hover, zeroLine = false }) {
  const points = useMemo(() => pointsInTimeFrame(allPoints, frameId), [allPoints, frameId])
  if (points.length < 2) return <div className="mh-chart-empty">Not enough history to chart.</div>

  const x = points.map(p => p[0])
  const y = points.map(p => p[1])
  const low = Math.min(...y)
  const high = Math.max(...y)
  const pad = (high - low) * 0.08 || Math.abs(high) * 0.05 || 1
  const range = [low - pad, high + pad]
  // Average lines outside the visible range are left off rather than squashing the line.
  const shapes = AVERAGE_LINES
    .map(avg => ({ avg, value: averages?.[avg.years] }))
    .filter(({ value }) => value != null && value >= range[0] && value <= range[1])
    .map(({ avg, value }) => ({
      type: 'line', xref: 'paper', x0: 0, x1: 1, y0: value, y1: value,
      line: { color: avg.color, width: 1.2, dash: 'dash' },
    }))
  if (zeroLine && range[0] < 0 && range[1] > 0) {
    shapes.push({ type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 0, y1: 0, line: { color: '#ef5350', width: 1, dash: 'dot' } })
  }

  // The wrapper holds the chart's height before Plotly draws, so cards below
  // don't shift after the page scrolls to them.
  return (
    <div className="mh-chart" style={{ minHeight: CHART_HEIGHT }}>
      <ThemedPlot
        themeSurface
        data={[
          // An invisible floor at the bottom of the view gives the line a filled area.
          { type: 'scatter', mode: 'lines', x, y: x.map(() => range[0]), line: { width: 0 }, hoverinfo: 'skip', showlegend: false },
          {
            type: 'scatter', mode: 'lines', x, y,
            line: { color: LINE_COLOR, width: 1.6 }, fill: 'tonexty', fillcolor: FILL_COLOR,
            hovertemplate: `%{x|%b %Y}<br>${hover}<extra></extra>`,
          },
          {
            type: 'scatter', mode: 'markers', x: [x[x.length - 1]], y: [y[y.length - 1]],
            marker: { color: LINE_COLOR, size: 7 }, hovertemplate: `Latest %{x|%b %d %Y}<br>${hover}<extra></extra>`,
          },
        ]}
        layout={{
          autosize: true, height: CHART_HEIGHT, margin: { t: 8, r: 14, b: 34, l: 62 },
          showlegend: false, hovermode: 'closest', dragmode: 'zoom',
          // Zoom resets when the time frame changes.
          uirevision: `${chartKey}-${frameId}`,
          xaxis: { type: 'date' },
          yaxis: { ...axis, range, fixedrange: false },
          shapes,
        }}
        config={PLOT_CONFIG}
        useResizeHandler
        style={{ width: '100%' }}
      />
    </div>
  )
}

export function TimeFrameBar({ frameId, onChange }) {
  return (
    <div className="mh-frames" role="group" aria-label="Chart time frame">
      <span className="mh-dim">Time frame</span>
      {MACRO_TIME_FRAMES.map(frame => (
        <button
          key={frame.id}
          type="button"
          className={`mh-frame${frame.id === frameId ? ' active' : ''}`}
          aria-pressed={frame.id === frameId}
          onClick={() => onChange(frame.id)}
        >
          {frame.label}
        </button>
      ))}
      <span className="mh-dim mh-frames-hint">Drag across a chart to zoom in; double-click it to zoom back out.</span>
    </div>
  )
}

export function AverageLegend() {
  return (
    <div className="mh-legend" aria-label="Average lines">
      {AVERAGE_LINES.map(avg => (
        <span key={avg.years} style={{ color: avg.color }}>╌ {avg.label}</span>
      ))}
    </div>
  )
}
