export const defaultFunds = [{ ticker: 'SPY', percent: '50' }, { ticker: 'SCHD', percent: '50' }]
export const maxFunds = 20
const storageKey = 'opportunity-cost.comparisons.v1'

// Keep the editable text separate from exact integer allocation units.
export const percentage = bp => String(bp / 100)
export function equalWeights(funds) {
  const each = Math.floor(10000 / funds.length)
  return funds.map((fund, i) => ({ ...fund, percent: percentage(each + Number(i < 10000 % funds.length)) }))
}

export function allocation(funds) {
  const symbols = new Set()
  let total = 0
  let error = ''
  const entries = funds.map(({ ticker, percent }) => {
    if (!/^[A-Z][A-Z0-9.-]{0,14}$/.test(ticker)) error ||= 'Enter a US ticker for each fund.'
    if (symbols.has(ticker)) error ||= ticker + ' appears more than once.'
    symbols.add(ticker)
    const bp = Math.round(Number(percent) * 100)
    if (!/^(?:\d+(?:\.\d{0,2})?|\.\d{1,2})$/.test(percent) || bp > 10000) {
      error ||= 'Enter 0 to 100% with up to two decimal places for each fund.'
    }
    total += bp || 0
    return [ticker, bp]
  })
  if (total !== 10000) error ||= (total < 10000 ? 'Add ' : 'Remove ') + percentage(Math.abs(10000 - total)) + '% to reach 100%.'
  return { total, entries, error }
}

export function readComparisons() {
  const list = JSON.parse(localStorage.getItem(storageKey) || '[]')
  if (!Array.isArray(list) || !list.every(item => item && typeof item.name === 'string' &&
      typeof item.reinvest === 'boolean' && Array.isArray(item.funds) &&
      item.funds.length > 0 && item.funds.length <= maxFunds && !allocation(item.funds).error)) {
    throw new Error('Invalid comparison data')
  }
  return list
}

export function writeComparisons(list) {
  localStorage.setItem(storageKey, JSON.stringify(list))
}
