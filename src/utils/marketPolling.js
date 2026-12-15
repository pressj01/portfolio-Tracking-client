const eastern = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/New_York', weekday: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
})

// A local guard for timers, including when connected to an older server.
// The server applies the exchange calendar to the IV sweep as well.
export function regularHours(now = new Date()) {
  const parts = Object.fromEntries(eastern.formatToParts(now).map(p => [p.type, p.value]))
  const minutes = Number(parts.hour) * 60 + Number(parts.minute)
  return !['Sat', 'Sun'].includes(parts.weekday) && minutes >= 570 && minutes < 960
}

// Keep checking the clock at the normal cadence so reopening doesn't wait
// for a long overnight timer. Initial page loads and manual actions are separate.
export function marketPolling(load, interval, closedInterval = 15 * 60 * 1000) {
  let last = Date.now()
  const timer = setInterval(() => {
    const now = Date.now()
    if (document.hidden || (!regularHours(now) && now - last < closedInterval)) return
    last = now
    load()
  }, interval)
  return () => clearInterval(timer)
}
