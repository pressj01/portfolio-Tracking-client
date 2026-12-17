import { shiftDay } from './cashCalendar.js'

export function marketImpact(result) {
  const factors = {}
  for (const h of result.holdings) {
    if (h.annual_income > 0 && Number.isFinite(h.income_after)) {
      factors[h.ticker.toUpperCase()] = Math.max(0, h.income_after / h.annual_income)
    }
  }
  return { factors, label: result.scenario.label, move: result.market_move,
    valueChange: result.totals.value_after - result.totals.value,
    assumptions: result.assumptions }
}

// Use pay dates and already-taxed amounts. Market losses do not debit cash.
export function stressEvents(events, drip, { cut, ticker, pause, market }) {
  const reduction = Math.min(100, Math.max(0, Number(cut) || 0)) / 100
  const payments = pause ? [...events, ...drip] : events
  return payments.map(event => {
    if (event.kind !== 'dividend') return event
    const symbol = event.name.toUpperCase()
    const factor = market?.factors[symbol] ?? 1
    const discount = !ticker || ticker === symbol ? reduction : 0
    const cents = Math.round(event.cents * factor * (1 - discount))
    return { ...event, cents, original: event.cents }
  })
}

export function extraBills(start, end, date, amount, recurring) {
  if (!(amount > 0) || !date || date < start || date > end) return []
  const items = []
  const day = Number(date.slice(-2))
  for (let due = date; due <= end;) {
    items.push({ date: due, cents: -amount, kind: 'stress', name: 'Extra expense', id: 'extra-' + due })
    if (!recurring) break
    // Clamp short months but return to the requested day in subsequent months.
    const next = new Date(due.slice(0, 7) + '-01')
    next.setUTCMonth(next.getUTCMonth() + 2, 0)
    next.setUTCDate(Math.min(day, next.getUTCDate()))
    due = next.toISOString().slice(0, 10)
  }
  return items
}

export function runway(base, scenario, opening, minimum) {
  const months = new Map()
  for (const [index, day] of scenario.days.entries()) {
    const key = day.date.slice(0, 7)
    if (!months.has(key)) months.set(key, { start: day.date, baseline: 0, incoming: 0, outgoing: 0 })
    const row = months.get(key)
    row.end = day.date
    row.baseline += base.days[index].incoming - base.days[index].outgoing
    row.incoming += day.incoming
    row.outgoing += day.outgoing
    row.net = row.incoming - row.outgoing
    row.closing = day.balance
  }
  const today = shiftDay(scenario.days[0].date, -1)
  const firstNegative = scenario.days.findIndex(day => day.balance < 0)
  return {
    months: [...months.values()],
    safeDays: opening < 0 ? 0 : firstNegative < 0 ? scenario.days.length : firstNegative,
    negative: opening < 0 ? today : scenario.days[firstNegative]?.date,
    breach: opening < minimum ? today : scenario.below[0]?.date,
    buffer: Math.max(0, minimum - Math.min(opening, scenario.lowest.balance)),
  }
}
