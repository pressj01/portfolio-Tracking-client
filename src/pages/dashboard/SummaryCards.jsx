import { formatPerformanceRange } from '../../utils/performancePeriods'
import { fmt, signedPct } from './format'

export function SummaryCard({ label, value, sub, note, color, className, title, action }) {
  return (
    <div className={`summary-card ${className || ''}`} title={title} style={title ? { cursor: 'help' } : undefined}>
      <div className="summary-label">{label}{title && <span aria-hidden="true" style={{ marginLeft: 4, opacity: 0.8 }}>ⓘ</span>}</div>
      <div className="summary-value" data-privacy-public={/ Ratio$|^Ulcer Index$/.test(label) ? '' : undefined}
        style={{ ...(color ? { color } : {}), ...(typeof value === 'string' || typeof value === 'number' ? { '--value-chars': String(value).length } : {}) }}>{value}</div>
      {sub && <div className="summary-sub">{sub}</div>}
      {note && <div className="summary-sub">{note}</div>}
      {action && <div style={{ marginTop: '0.45rem' }}>{action}</div>}
    </div>
  )
}


export function BenchmarkBetaCard({ benchmark, onBenchmarkChange, beta, exposure }) {
  const options = [
    { key: 'sp500', label: 'S&P 500' },
    { key: 'nasdaq', label: 'Nasdaq' },
  ]
  const benchmarkLabel = options.find(option => option.key === benchmark)?.label || 'benchmark'
  const betaNumber = beta == null ? null : Number(beta)
  const value = betaNumber == null || !Number.isFinite(betaNumber) ? '--' : `${betaNumber.toFixed(2)}x`
  const relativeMovePct = betaNumber == null || !Number.isFinite(betaNumber) ? null : betaNumber * 100
  const onePctMove = exposure == null || !Number.isFinite(Number(exposure)) ? null : exposure * 0.01
  const betaBucket = betaNumber == null || !Number.isFinite(betaNumber)
    ? null
    : betaNumber < 0.5
      ? 'Below conservative income'
      : betaNumber <= 0.7
        ? 'Conservative income'
        : betaNumber <= 0.9
          ? 'Balanced income'
          : betaNumber <= 1.15
            ? 'Aggressive income'
            : 'Very aggressive income'

  return (
    <div
      className="summary-card summary-card-beta"
      title="Portfolio beta compares the portfolio's return sensitivity to the selected benchmark."
    >
      <div className="summary-label-row">
        <div className="summary-label">Portfolio Beta</div>
        <div className="benchmark-toggle" aria-label="Beta benchmark">
          {options.map(option => (
            <button
              key={option.key}
              type="button"
              className={benchmark === option.key ? 'active' : ''}
              onClick={() => onBenchmarkChange(option.key)}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>
      <div className="summary-value" style={{ '--value-chars': String(value).length }}>{value}</div>
      {relativeMovePct == null ? (
        <div className="summary-sub">Relative move unavailable</div>
      ) : (
        <>
          <div className="summary-sub">{betaBucket}</div>
          <div className="summary-sub">~{relativeMovePct.toFixed(0)}% of {benchmarkLabel} moves</div>
          {onePctMove != null && <div className="summary-sub">~{fmt(onePctMove, 0)} per 1% benchmark move</div>}
        </>
      )}
    </div>
  )
}

const ACCOUNT_ALPHA_BENCHMARK_LABELS = { SPY: 'S&P 500', QQQ: 'Nasdaq-100' }

// Rendered only when the backend says the data supports the number: the
// account's alpha needs its deposits and withdrawals, so a portfolio without
// an imported activity history shows nothing rather than a misleading figure.
export function AccountAlphaCard({ data }) {
  const alpha = Number(data.alpha)
  const benchmark = ACCOUNT_ALPHA_BENCHMARK_LABELS[data.benchmark] || data.benchmark
  return (
    <SummaryCard
      className="summary-card-account-alpha"
      label="Account Alpha"
      value={`${signedPct(alpha)}/yr`}
      color={alpha > 0 ? 'var(--pos)' : alpha < 0 ? 'var(--neg)' : undefined}
      sub={`Account ${signedPct(data.account_return)} vs ${data.benchmark} ${signedPct(data.benchmark_return)}`}
      note={`β ${Number(data.beta).toFixed(2)} vs ${benchmark} · ${formatPerformanceRange(data.start_date, data.end_date)}`}
      title={
        'Annualized return the whole account earned beyond what its market exposure (beta) explains, '
        + 'after removing deposits and withdrawals. See "Understanding Account Alpha" below.'
      }
    />
  )
}
