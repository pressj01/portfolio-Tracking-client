
// ── ETF closure risk (fund too small to be profitable for the issuer) ──────────
export const CLOSURE_TIER = {
  high: { rank: 3, label: 'High', color: 'var(--neg)' },
  elevated: { rank: 2, label: 'Elevated', color: 'var(--warning-money)' },
  watch: { rank: 1, label: 'Watch', color: 'var(--warning-text)' },
  ok: { rank: 0, label: 'OK', color: 'var(--pos)' },
  new: { rank: -1, label: 'New', color: 'var(--text-dim)' },
  unknown: { rank: -1, label: '?', color: 'var(--text-dim)' },
}
export const closureRank = (info) => CLOSURE_TIER[info?.tier]?.rank ?? -2
export const isAtClosureRisk = (info) => ['watch', 'elevated', 'high'].includes(info?.tier)
