// Session-only labels for matching securities in chart text and other
// free-form labels. Never retain the response objects or account data.
const symbols = new Set()
const names = new Set()
const listeners = new Set()
let version = 0

export function subscribeLabels(listener) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export const labelVersion = () => version

export function rememberSecurities(data) {
  const before = symbols.size + names.size
  function visit(row) {
    if (!row || typeof row !== 'object') return
    if (Array.isArray(row)) {
      row.forEach(visit)
      return
    }
    const symbol = row.ticker || row.symbol
    if (typeof symbol === 'string' && symbol.trim()) {
      const ticker = symbol.trim().toUpperCase()
      symbols.add(ticker)
      for (const value of [row.description, row.name, row.company_name, row.security_name, row.fund_name, row.longName, row.shortName]) {
        if (typeof value === 'string' && value.trim().length > 1 && value.trim().toUpperCase() !== ticker) {
          names.add(value.trim())
        }
      }
    }
    if (Array.isArray(row.tickers)) {
      for (const value of row.tickers) if (typeof value === 'string' && value.trim()) symbols.add(value.trim().toUpperCase())
    }
    for (const key in row) if (typeof row[key] === 'object') visit(row[key])
  }
  visit(data)
  if (before !== symbols.size + names.size) {
    version++
    listeners.forEach(listener => listener())
  }
}

// Index by first word so large scanner results don't need one enormous regex.
export function securityMask({ tickers, companies }) {
  if (!tickers && !companies) return text => text
  const buckets = new Map()
  function add(label, exact) {
    const key = label.match(/^[\p{L}\d]+|^./u)?.[0].toLowerCase()
    if (!key) return
    if (!buckets.has(key)) buckets.set(key, [])
    buckets.get(key).push({ label: exact ? label : label.toLowerCase(), exact })
  }
  if (companies) names.forEach(name => add(name, false))
  if (tickers) symbols.forEach(symbol => add(symbol, true))
  for (const list of buckets.values()) list.sort((a, b) => b.label.length - a.label.length)
  return text => {
    let output = ''
    let end = 0
    for (const { index, 0: word } of text.matchAll(/[\p{L}\d]+|[^\s]/gu)) {
      if (index < end) continue
      const candidates = buckets.get(word.toLowerCase())
      if (!candidates) continue
      for (const { label, exact } of candidates) {
        const part = text.slice(index, index + label.length)
        if ((exact ? part : part.toLowerCase()) !== label) continue
        if (/[\p{L}\d]/u.test(text[index + part.length] || '')) continue
        output += text.slice(end, index) + '••••'
        end = index + part.length
        break
      }
    }
    return end ? output + text.slice(end) : text
  }
}
