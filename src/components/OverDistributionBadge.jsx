import { Link } from 'react-router-dom'

// Keep the outer span for the fixed-width Holdings column.
export default function OverDistributionBadge({ over, title, style, ticker }) {
  if (!over) return null
  const market = over.kind === 'market'
  const label = market ? 'Fell with market' : '▼ Over-distributing'
  return <span className={`ci-over-dist${market ? ' ci-over-dist--market' : ''}`} title={title} style={style}>
    {ticker ? <Link to={`/income-health?tab=sustainability&ticker=${encodeURIComponent(ticker)}`}
      style={{ color: 'inherit' }} onClick={event => event.stopPropagation()}
      aria-label={`${ticker} ${label}, view sustainability timeline`}>{label}</Link> : label}
  </span>
}
