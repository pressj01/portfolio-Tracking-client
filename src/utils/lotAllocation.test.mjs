import assert from 'node:assert/strict'
import test from 'node:test'
import { isWholeLot, lotAllocTotal, toggleWholeLot } from './lotAllocation.js'

test('lotAllocTotal sums typed amounts and ignores blanks', () => {
  assert.equal(lotAllocTotal({ 1: '2.5', 2: '', 3: '10' }), 12.5)
  assert.equal(lotAllocTotal({}), 0)
  assert.equal(lotAllocTotal(null), 0)
})

test('isWholeLot matches the remaining share count within a tiny tolerance', () => {
  assert.equal(isWholeLot('12.345', 12.345), true)
  assert.equal(isWholeLot('12.3450000001', '12.345'), true)
  assert.equal(isWholeLot('12', 12.345), false)
  assert.equal(isWholeLot('', 12), false)
  assert.equal(isWholeLot('0', 0), false)
})

test('checking a lot fills in its full remaining shares', () => {
  const { alloc, saved } = toggleWholeLot({ alloc: { 7: '1' }, saved: {}, lotId: 9, sharesRemaining: 40.125, checked: true })
  assert.deepEqual(alloc, { 7: '1', 9: '40.125' })
  assert.deepEqual(saved, { 9: '' })
  assert.equal(lotAllocTotal(alloc), 41.125)
})

test('unchecking restores what was typed before', () => {
  const checked = toggleWholeLot({ alloc: { 9: '5' }, saved: {}, lotId: 9, sharesRemaining: 40, checked: true })
  assert.deepEqual(checked.alloc, { 9: '40' })
  const unchecked = toggleWholeLot({ ...checked, lotId: 9, sharesRemaining: 40, checked: false })
  assert.deepEqual(unchecked.alloc, { 9: '5' })
  assert.deepEqual(unchecked.saved, {})
})

test('unchecking clears the lot when nothing was typed before', () => {
  const checked = toggleWholeLot({ alloc: {}, saved: {}, lotId: 3, sharesRemaining: 8, checked: true })
  const unchecked = toggleWholeLot({ ...checked, lotId: 3, sharesRemaining: 8, checked: false })
  assert.deepEqual(unchecked.alloc, {})
})

test('unchecking a lot whose full amount was typed by hand clears it', () => {
  const unchecked = toggleWholeLot({ alloc: { 3: '8' }, saved: {}, lotId: 3, sharesRemaining: 8, checked: false })
  assert.deepEqual(unchecked.alloc, {})
})
