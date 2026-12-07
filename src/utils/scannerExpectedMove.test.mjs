import assert from 'node:assert/strict'
import test from 'node:test'

import {
  expectedMove,
  ivAsDecimal,
  scannerRowExpectedMove,
  strikeInExpectedMoves,
} from './scannerExpectedMove.js'

const close = (actual, expected, tolerance = 1e-6) => assert.ok(
  Math.abs(actual - expected) <= tolerance,
  `expected ${actual} to be within ${tolerance} of ${expected}`,
)

test('expected move is spot × IV × √(DTE/365)', () => {
  const em = expectedMove({ price: 100, iv: 0.3, dte: 365 })
  close(em.move, 30)
  close(em.movePct, 30)
  close(em.low, 70)
  close(em.high, 130)
  close(expectedMove({ price: 400, iv: 0.2, dte: 30 }).move, 400 * 0.2 * Math.sqrt(30 / 365))
})

test('IV in percentage points is read as a decimal', () => {
  assert.equal(ivAsDecimal(32), 0.32)
  assert.equal(ivAsDecimal(0.32), 0.32)
  assert.equal(ivAsDecimal(0), null)
  close(expectedMove({ price: 100, iv: 30, dte: 365 }).move, 30)
})

test('missing inputs give no expected move', () => {
  assert.equal(expectedMove({ price: null, iv: 0.3, dte: 30 }), null)
  assert.equal(expectedMove({ price: 100, iv: null, dte: 30 }), null)
  assert.equal(expectedMove({ price: 100, iv: 0.3, dte: 0 }), null)
})

test('strikes are measured in expected moves from spot', () => {
  const em = expectedMove({ price: 100, iv: 0.3, dte: 365 })
  close(strikeInExpectedMoves(115, em), 0.5)
  close(strikeInExpectedMoves(70, em), -1)
  assert.equal(strikeInExpectedMoves(null, em), null)
})

test('a scanner row falls back to its legs when ATM IV is missing', () => {
  const legs = [{ opt_type: 'CALL', iv: 0.2 }, { opt_type: 'CALL', iv: 0.4 }, { opt_type: 'STOCK', iv: 9 }]
  close(scannerRowExpectedMove({ price: 100, dte: 365 }, legs).move, 30)
  close(scannerRowExpectedMove({ price: 100, dte: 365, atm_iv: 0.1 }, legs).move, 10)
  assert.equal(scannerRowExpectedMove({ price: 100, dte: 365 }, []), null)
})
