export function shiftDay(date, days) {
  const value = new Date(date)
  value.setUTCDate(value.getUTCDate() + days)
  return value.toISOString().slice(0, 10)
}

// Inputs and running totals are integer cents in the display currency.
export function forecast({ start, end, events, opening, minimum, estimates, delays, expenses }) {
  const byDate = new Map()
  for (const event of [...events, ...expenses]) {
    if (event.estimated && !estimates) continue
    const date = delays[event.id] || event.date
    if (!byDate.has(date)) byDate.set(date, [])
    byDate.get(date).push(event)
  }
  let balance = opening
  const days = []
  let lowest
  for (let date = start; date <= end; date = shiftDay(date, 1)) {
    const items = byDate.get(date) || []
    const day = { date, items, opening: balance, incoming: 0, outgoing: 0 }
    for (const item of items) {
      if (item.cents > 0) day.incoming += item.cents
      else day.outgoing -= item.cents
    }
    balance += day.incoming - day.outgoing
    day.balance = balance
    day.below = balance < minimum
    days.push(day)
    if (!lowest || balance < lowest.balance) lowest = day
  }
  return { days, lowest, closing: balance, below: days.filter(day => day.below) }
}
