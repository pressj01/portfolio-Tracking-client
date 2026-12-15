// Number and date formatting shared by the Dashboard and its panels.
import { formatMoney } from '../../utils/money'

export const fmt = (v, d = 2) => formatMoney(v, { digits: d, zeroIfInvalid: true })
// Risk ratios arrive rounded to two decimals. Show both, so a real zero reads
// "0.00" rather than a bare "0" that looks like missing data.
export const fmtRatio = (v) => {
  const n = v == null || v === '' ? NaN : Number(v)
  return Number.isFinite(n) ? n.toFixed(2) : '—'
}
export const shortDate = (value) => {
  if (!value) return ''
  const d = new Date(`${value}T00:00:00`)
  if (Number.isNaN(d.getTime())) return ''
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}
export const pct = (v) => (v == null || !Number.isFinite(Number(v)) ? '—' : (Number(v) * 100).toFixed(2) + '%')

export const signedPct = (fraction, digits = 2) => {
  const value = Number(fraction) * 100
  if (!Number.isFinite(value)) return '--'
  return `${value > 0 ? '+' : ''}${value.toFixed(digits)}%`
}

export const monthShort = key => new Date(`${key}-01T00:00:00`).toLocaleDateString(undefined, { month: 'short' })
export const monthLong = key => new Date(`${key}-01T00:00:00`).toLocaleDateString(undefined, { month: 'short', year: 'numeric' })
export const signedMoney = value => formatMoney(value, { signed: true, digits: 0 })

export const signedQuotePct = (value) => {
  const n = value == null ? NaN : Number(value)
  return Number.isFinite(n) ? `${n >= 0 ? '+' : ''}${n.toFixed(2)}%` : 'Unavailable'
}
export const quotePctColor = (value) => {
  const n = value == null ? NaN : Number(value)
  if (!Number.isFinite(n)) return 'var(--text-dim)'
  return n >= 0 ? 'var(--pos)' : 'var(--neg)'
}

/** Parse JSON from a fetch response, throwing on non-OK status. */
export function safeJson(r) {
  if (!r.ok) throw new Error(`Request failed (${r.status})`)
  return r.json()
}
