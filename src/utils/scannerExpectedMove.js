// The one-standard-deviation expected move to expiration, priced the usual
// way: spot × ATM IV × √(DTE / 365). Roughly two times in three the underlying
// finishes inside spot ± this amount, under the same lognormal model the
// scanner's probabilities use.
const DAYS_PER_YEAR = 365

const positive = value => {
  const number = Number(value)
  return Number.isFinite(number) && number > 0 ? number : null
}

// Scanners report ATM IV as a decimal (0.32). A few legacy paths report
// percentage points (32); anything above 3 (300% vol) is treated as that.
export function ivAsDecimal(value) {
  const iv = positive(value)
  if (iv == null) return null
  return iv > 3 ? iv / 100 : iv
}

export function expectedMove({ price, iv, dte }) {
  const spot = positive(price)
  const vol = ivAsDecimal(iv)
  const days = positive(dte)
  if (spot == null || vol == null || days == null) return null
  const move = spot * vol * Math.sqrt(days / DAYS_PER_YEAR)
  return {
    spot,
    iv: vol,
    dte: days,
    move,
    movePct: move / spot * 100,
    low: Math.max(0, spot - move),
    high: spot + move,
  }
}

// How far a strike sits from the current price, in expected moves.
// Positive is above spot, negative below.
export function strikeInExpectedMoves(strike, em) {
  const value = positive(strike)
  if (value == null || !em?.move) return null
  return (value - em.spot) / em.move
}

// The scanner row's expected move: its ATM IV, else the average IV of its
// option legs, over the trade's days to expiration.
export function scannerRowExpectedMove(meta, legs = []) {
  const legIvs = (legs || [])
    .filter(leg => String(leg?.opt_type || '').toUpperCase() !== 'STOCK')
    .map(leg => ivAsDecimal(leg?.iv))
    .filter(value => value != null)
  const iv = ivAsDecimal(meta?.atm_iv)
    ?? (legIvs.length ? legIvs.reduce((sum, value) => sum + value, 0) / legIvs.length : null)
  return expectedMove({ price: meta?.price, iv, dte: meta?.dte })
}
