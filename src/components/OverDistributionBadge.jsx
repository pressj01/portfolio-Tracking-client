// The TR/Und badge, shared by the Dashboard and Holdings tables: red when the
// fund paid out more than it earned; grey when a falling market explains it.
export default function OverDistributionBadge({ over, title, style }) {
  if (!over) return null
  if (over.kind === 'market') return <span className="ci-over-dist ci-over-dist--market" title={title} style={style}>Fell with market</span>
  return <span className="ci-over-dist" title={title} style={style}>▼ Over-distributing</span>
}
