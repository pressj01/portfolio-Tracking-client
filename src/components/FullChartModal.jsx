import React, { useEffect, useRef, useState } from 'react'
import ETFScreen from '../pages/ETFScreen'

// The full Stock and ETF Analysis chart (studies, drawings, levels, patterns,
// Returns and Markov tabs) in a pop-up over the current screen. Opens on one year
// of daily bars; Escape, the × or a click outside closes it.
export default function FullChartModal({ ticker, onClose }) {
  const nonce = useRef(0)
  const [request, setRequest] = useState(() => ({ ticker, period: '1y', interval: '', nonce: ++nonce.current }))
  const first = useRef(ticker)

  useEffect(() => {
    if (first.current === ticker) return
    first.current = ticker
    setRequest({ ticker, period: '1y', interval: '', nonce: ++nonce.current })
  }, [ticker])

  useEffect(() => {
    const onKey = e => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="full-chart-backdrop" onMouseDown={e => { if (e.target === e.currentTarget) onClose() }}>
      <div className="full-chart-modal" role="dialog" aria-modal="true" aria-label={`${ticker} chart`}>
        <div className="full-chart-head">
          <span>{ticker} · Stock and ETF Analysis</span>
          <button type="button" onClick={onClose} aria-label="Close chart" title="Close (Esc)">×</button>
        </div>
        <ETFScreen embedded request={request} />
      </div>
    </div>
  )
}

// A ticker shown as a link that opens the full chart.
export function ChartLink({ ticker, label, onOpen, style }) {
  return (
    <button type="button" className="chart-link" title={`Open the ${ticker} chart`} style={style}
      onClick={e => { e.stopPropagation(); onOpen(ticker) }}>
      {label ?? ticker}
    </button>
  )
}
