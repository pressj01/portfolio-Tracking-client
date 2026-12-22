// Price and yield for a security being bought, shared by the Replacement
// Analyzer and Trade Preview. A held position supplies its own price and income
// estimate; a new symbol is looked up through the Dividend Calculator.

export async function request(pf, path, signal, body) {
  const response = await pf(path, { signal, ...(body && {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }) })
  const data = await response.json()
  if (!response.ok || data.error) throw new Error(data.error || 'Could not load data.')
  return data
}

// row: { ticker, override } — override is a yield percentage or ''.
// book: positions() rows from utils/replacement.
export async function resolveBuy(row, book, pf, signal) {
  const held = book.find(p => p.ticker === row.ticker)
  const manual = row.override !== ''
  if (held && (manual || held.income != null)) {
    return { ...row, price: held.price, yieldPct: manual ? row.override : held.income / held.value * 100,
      source: manual ? 'Override' : 'Holdings' }
  }
  const quote = await request(pf, '/api/dividend-calc/lookup/' + encodeURIComponent(row.ticker), signal)
  if (quote.currency && quote.currency !== 'USD') throw new Error(row.ticker + ' is quoted in ' + quote.currency + '. Choose a USD listing.')
  if (quote.ticker !== row.ticker || !(quote.price > 0)) throw new Error('No matching price for ' + row.ticker + '. Check the symbol.')
  return { ...row, price: held?.price ?? quote.price, yieldPct: manual ? row.override : quote.yield_pct,
    source: manual ? 'Override' : 'Dividend Calculator' }
}
